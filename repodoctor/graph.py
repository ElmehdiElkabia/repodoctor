"""Discover components from static configuration and attach existing diagnostic evidence."""

from collections.abc import Sequence
from dataclasses import replace

from .compose import Compose, Port
from .graph_models import (
    ComponentKind,
    ComponentState,
    Confidence,
    DependencyMap,
    Evidence,
    GraphEdge,
    GraphNode,
    Relationship,
)
from .models import CheckResult, Finding
from .project import Project

_MAX_NODES = 120
_MAX_EDGES = 240

_NODE_FRAMEWORKS: dict[str, tuple[str, ComponentKind]] = {
    "next": ("Next.js", "frontend"),
    "react": ("React", "frontend"),
    "vue": ("Vue", "frontend"),
    "nuxt": ("Nuxt", "frontend"),
    "@angular/core": ("Angular", "frontend"),
    "svelte": ("Svelte", "frontend"),
    "@sveltejs/kit": ("SvelteKit", "frontend"),
    "astro": ("Astro", "frontend"),
    "express": ("Express", "backend"),
    "fastify": ("Fastify", "backend"),
    "@nestjs/core": ("NestJS", "backend"),
    "koa": ("Koa", "backend"),
}
_PYTHON_FRAMEWORKS: dict[str, tuple[str, ComponentKind]] = {
    "django": ("Django", "backend"),
    "fastapi": ("FastAPI", "backend"),
    "flask": ("Flask", "backend"),
    "starlette": ("Starlette", "backend"),
    "litestar": ("Litestar", "backend"),
}

_DATA_STORES: dict[str, tuple[str, ComponentKind, tuple[str, ...], tuple[str, ...]]] = {
    "postgres": (
        "PostgreSQL",
        "database",
        ("pg", "postgres"),
        ("psycopg", "psycopg2", "psycopg2-binary", "asyncpg"),
    ),
    "mysql": (
        "MySQL",
        "database",
        ("mysql", "mysql2"),
        ("mysqlclient", "pymysql", "mysql-connector-python"),
    ),
    "mariadb": ("MariaDB", "database", ("mariadb",), ("mariadb",)),
    "mongo": ("MongoDB", "database", ("mongodb", "mongoose"), ("pymongo", "motor")),
    "redis": ("Redis", "cache", ("redis", "ioredis"), ("redis",)),
    "valkey": (
        "Valkey",
        "cache",
        ("@valkey/valkey-glide",),
        ("valkey", "valkey-glide"),
    ),
    "memcached": (
        "Memcached",
        "cache",
        ("memcached", "memjs"),
        ("pymemcache", "python-memcached"),
    ),
}


class _Graph:
    def __init__(
        self, findings: Sequence[Finding], checks: Sequence[CheckResult]
    ) -> None:
        self.nodes: dict[str, GraphNode] = {}
        self.edges: dict[str, GraphEdge] = {}
        self.findings = findings
        self.checks = {check.id: check for check in checks}
        self.truncated = False

    def node(self, node: GraphNode) -> None:
        if node.id not in self.nodes and len(self.nodes) >= _MAX_NODES:
            self.truncated = True
            return
        self.nodes.setdefault(node.id, node)

    def link(
        self,
        source: str,
        target: str,
        label: str,
        evidence: Evidence,
        confidence: Confidence = "verified",
        relationship: Relationship = "association",
    ) -> None:
        if source not in self.nodes or target not in self.nodes:
            return
        edge_id = f"{source}>{target}:{label}"
        if edge_id not in self.edges and len(self.edges) >= _MAX_EDGES:
            self.truncated = True
            return
        self.edges[edge_id] = GraphEdge(
            edge_id, source, target, label, confidence, evidence, relationship
        )

    def checked(
        self,
        node: GraphNode,
        check_ids: tuple[str, ...],
        indexes: tuple[int, ...] | None = None,
    ) -> None:
        related = tuple(check_id for check_id in check_ids if check_id in self.checks)
        if indexes is None:
            indexes = tuple(
                index
                for check_id in related
                for index in self.checks[check_id].finding_indexes
            )
        state: ComponentState = "unknown"
        if any(self.findings[index].severity == "error" for index in indexes):
            state = "failed"
        elif indexes:
            state = "warning"
        elif related:
            state = "healthy"
        self.node(
            replace(node, state=state, check_ids=related, finding_indexes=indexes)
        )


def _node_dependencies(project: Project) -> dict[str, str]:
    return {
        name: "package.json"
        for section in ("dependencies", "devDependencies", "optionalDependencies")
        if isinstance(entries := project.node.get(section), dict)
        for name, version in entries.items()
        if isinstance(version, str)
    }


def _frameworks(
    graph: _Graph, language: str, dependencies: dict[str, str]
) -> list[str]:
    catalog = _NODE_FRAMEWORKS if language == "node" else _PYTHON_FRAMEWORKS
    checks: tuple[str, ...] = (f"{language}-runtime", f"{language}-dependencies")
    if language == "python":
        checks += ("python-source",)
    backend_ids = []
    for dependency, (label, kind) in catalog.items():
        if dependency not in dependencies:
            continue
        component_id = f"framework:{language}:{dependency}"
        evidence = Evidence(
            dependencies[dependency], f"Direct declaration of {dependency}."
        )
        graph.checked(GraphNode(component_id, label, kind, evidence), checks)
        graph.link("project", component_id, "Declares framework", evidence)
        if kind == "backend":
            backend_ids.append(component_id)
    return backend_ids


def data_store(image: str | None) -> str | None:
    """Return the technology name of a recognized data store image."""
    store = _DATA_STORES.get(_image_store(image))
    return store[0] if store else None


def _image_store(image: str | None) -> str:
    if not image or "$" in image:
        return ""
    return image.split("@", 1)[0].rsplit("/", 1)[-1].split(":", 1)[0]


def _service_ports(graph: _Graph, service_id: str, port: Port, path: str) -> None:
    if port.published is None:
        port_id = f"{service_id}:port:{port.protocol}:{port.target}"
        label = f"Container {port.protocol.upper()} {port.target}"
        relation = "Exposes container port"
        detail = f"Declares container {port.protocol.upper()} port {port.target}."
    else:
        port_id = f"port:{port.protocol}:{port.published}"
        label = f"Host {port.protocol.upper()} {port.published}"
        relation = f"Publishes {port.target}"
        detail = f"Maps container port {port.target} to host {port.protocol.upper()} port {port.published}."
    evidence = Evidence(path, detail)
    graph.node(GraphNode(port_id, label, "port", evidence))
    graph.link(
        service_id,
        port_id,
        relation,
        evidence,
        relationship="port_binding" if port.published is not None else "association",
    )


def _services(graph: _Graph, compose: Compose) -> dict[str, list[str]]:
    stores: dict[str, list[str]] = {}
    graph.truncated |= compose.truncated
    for service in compose.services:
        service_id = f"service:{service.name}"
        store = _image_store(service.image)
        if store in _DATA_STORES:
            technology, kind, _, _ = _DATA_STORES[store]
            evidence = Evidence(
                compose.path, f"Compose service uses a recognized {technology} image."
            )
            stores.setdefault(store, []).append(service_id)
        else:
            technology, kind = None, "service"
            evidence = Evidence(compose.path, "Service declared in Docker Compose.")
        graph.node(GraphNode(service_id, service.name, kind, evidence, technology))
        graph.link(
            "docker",
            service_id,
            "Defines service",
            Evidence(compose.path, "Compose services entry."),
            relationship="docker_host",
        )
        if service.builds_root:
            graph.link(
                service_id,
                "project",
                "Builds workspace",
                Evidence(compose.path, "Build context is the repository root."),
            )
        for port in service.ports:
            _service_ports(graph, service_id, port, compose.path)

    for service in compose.services:
        for dependency in service.dependencies:
            graph.link(
                f"service:{service.name}",
                f"service:{dependency}",
                "Depends on",
                Evidence(compose.path, "Explicit Compose depends_on declaration."),
                relationship="dependency",
            )
    return stores


def _infer_data_links(
    graph: _Graph,
    dependencies: dict[str, str],
    backends: list[str],
    stores: dict[str, list[str]],
    language: str,
) -> None:
    source = backends[0] if len(backends) == 1 else "project"
    for store, (technology, kind, node_drivers, python_drivers) in _DATA_STORES.items():
        drivers = node_drivers if language == "node" else python_drivers
        driver = next((name for name in drivers if name in dependencies), None)
        if driver is None:
            continue
        candidates = stores.get(store, [])
        if len(candidates) > 1:
            continue
        evidence = Evidence(
            dependencies[driver],
            f"Declared {driver} client suggests a {technology} dependency.",
        )
        target = candidates[0] if candidates else f"data-hint:{store}"
        if not candidates:
            graph.node(GraphNode(target, technology, kind, evidence, "Client hint"))
        graph.link(source, target, "Likely uses", evidence, "inferred", "dependency")


def discover(
    project: Project,
    checks: Sequence[CheckResult],
    port_findings: dict[int, tuple[int, ...]],
    compose: Compose | None,
) -> DependencyMap:
    graph = _Graph(project.findings, checks)
    if project.kinds or project.ports or project.docker or compose is not None:
        graph.checked(
            GraphNode(
                "project",
                "Repository",
                "project",
                Evidence(".", "The selected repository root."),
            ),
            ("metadata",),
        )

    node_dependencies = _node_dependencies(project)
    node_backends = _frameworks(graph, "node", node_dependencies)
    python_backends = _frameworks(graph, "python", project.python_dependencies)

    for port, findings in port_findings.items():
        port_id = f"port:tcp:{port}"
        evidence = Evidence(
            project.config_path,
            f"TCP port {port} is configured for a local bind check.",
        )
        graph.checked(
            GraphNode(port_id, f"Host TCP {port}", "port", evidence),
            ("ports",),
            findings,
        )
        graph.link("project", port_id, "Checks port", evidence)

    docker_file = (
        compose.path
        if compose
        else "Dockerfile"
        if project.has_entry("Dockerfile")
        else project.config_path
    )
    if compose is not None or project.docker:
        evidence = Evidence(
            docker_file, "Docker configuration discovered for this repository."
        )
        graph.checked(
            GraphNode("docker", "Local Docker", "docker", evidence), ("docker",)
        )
        graph.link("project", "docker", "Configures Docker", evidence)

    stores = _services(graph, compose) if compose else {}
    _infer_data_links(graph, node_dependencies, node_backends, stores, "node")
    _infer_data_links(
        graph, project.python_dependencies, python_backends, stores, "python"
    )
    return DependencyMap(
        tuple(graph.nodes.values()), tuple(graph.edges.values()), graph.truncated
    )
