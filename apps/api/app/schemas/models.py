from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ImportUrlRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=2048, description="Public HTTPS Git repository URL")
    branch: str | None = Field(default=None, max_length=128, description="Optional branch name")
    name: str | None = Field(default=None, max_length=100, description="Optional display name")


class ImportFixtureRequest(BaseModel):
    fixture_id: Literal["small_python_project"] = "small_python_project"


class LanguageStat(BaseModel):
    language: str
    file_count: int
    percentage: float


class RepositoryCounts(BaseModel):
    files: int = 0
    python_files: int = 0
    symbols: int = 0
    relationships: int = 0
    external_packages: int = 0
    circular_groups: int = 0
    unresolved_imports: int = 0
    parse_errors: int = 0


class RepositoryResponse(BaseModel):
    id: str
    name: str
    source_type: Literal["git", "zip", "fixture"]
    source_url: str | None = None
    branch: str | None = None
    commit_hash: str | None = None
    status: str
    primary_languages: list[LanguageStat] = Field(default_factory=list)
    counts: RepositoryCounts = Field(default_factory=RepositoryCounts)
    error_message: str | None = None
    created_at: str
    last_analysed_at: str | None = None
    latest_job_id: str | None = None


class AnalysisJobResponse(BaseModel):
    id: str
    repository_id: str
    status: Literal["queued", "running", "complete", "failed"]
    stage: Literal[
        "queued",
        "fetching",
        "scanning",
        "parsing",
        "resolving_imports",
        "building_graph",
        "complete",
        "failed",
    ]
    error_message: str | None = None
    started_at: str | None = None
    completed_at: str | None = None


class ImportCreatedResponse(BaseModel):
    repository: RepositoryResponse
    job: AnalysisJobResponse


class GraphNodeSchema(BaseModel):
    id: str
    node_type: str
    label: str
    path: str | None = None
    qualified_name: str | None = None
    language: str | None = None
    file_type: str | None = None
    line_count: int | None = None
    start_line: int | None = None
    end_line: int | None = None
    parent_id: str | None = None
    file_id: str | None = None
    is_entry_point: bool = False
    entry_point_reason: str | None = None
    parse_error: str | None = None
    docstring_summary: str | None = None
    in_degree: int = 0
    out_degree: int = 0
    symbol_count: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)


class GraphEdgeSchema(BaseModel):
    id: str
    source: str
    target: str
    relationship_type: str
    resolution_status: str = "resolved"
    metadata: dict[str, Any] = Field(default_factory=dict)


class GraphMetaSchema(BaseModel):
    total_nodes: int
    total_edges: int
    hidden_nodes_count: int
    hidden_edges_count: int
    filters_active: bool


class GraphResponse(BaseModel):
    view: str
    nodes: list[GraphNodeSchema]
    edges: list[GraphEdgeSchema]
    meta: GraphMetaSchema


class FileTreeNode(BaseModel):
    id: str
    name: str
    path: str
    node_type: Literal["directory", "file"]
    language: str | None = None
    file_type: str | None = None
    line_count: int | None = None
    symbol_count: int | None = None
    in_degree: int | None = None
    out_degree: int | None = None
    is_entry_point: bool = False
    parse_error: str | None = None
    children: list[FileTreeNode] = Field(default_factory=list)


FileTreeNode.model_rebuild()


class FilesResponse(BaseModel):
    repository_id: str
    total_files: int
    directories: list[str]
    tree: list[FileTreeNode]


class SymbolItem(BaseModel):
    id: str
    name: str
    qualified_name: str
    kind: str
    path: str
    file_id: str
    start_line: int
    end_line: int
    parent_id: str | None = None
    is_async: bool = False
    docstring_summary: str | None = None


class SymbolsResponse(BaseModel):
    repository_id: str
    total: int
    items: list[SymbolItem]


class SearchResultItem(BaseModel):
    id: str
    node_type: str
    label: str
    qualified_name: str | None = None
    path: str | None = None
    file_id: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    language: str | None = None
    match_score: int


class SearchResponse(BaseModel):
    query: str
    total: int
    results: list[SearchResultItem]


class RelatedEdgeItem(BaseModel):
    edge_id: str
    relationship_type: str
    resolution_status: str
    node_id: str
    label: str
    node_type: str
    path: str | None = None
    lines: list[int] = Field(default_factory=list)


class NodeDetailResponse(BaseModel):
    node: GraphNodeSchema
    containing_file: GraphNodeSchema | None = None
    breadcrumb: list[str] = Field(default_factory=list)
    symbols: list[GraphNodeSchema] = Field(default_factory=list)
    inbound: list[RelatedEdgeItem] = Field(default_factory=list)
    outbound: list[RelatedEdgeItem] = Field(default_factory=list)
    unresolved_imports: list[dict[str, Any]] = Field(default_factory=list)


class ImpactFileRef(BaseModel):
    node_id: str
    label: str
    path: str | None = None
    node_type: str
    language: str | None = None


class NodeImpactResponse(BaseModel):
    node_id: str
    scoped_to_file_id: str
    scoped_to_path: str
    direct_dependants: list[ImpactFileRef]
    transitive_dependants: list[ImpactFileRef]
    direct_dependencies: list[ImpactFileRef]
    transitive_dependencies: list[ImpactFileRef]
    external_dependencies: list[ImpactFileRef]
    example_chains: list[list[str]]
    disclaimer: str


class SourceViewResponse(BaseModel):
    path: str
    language: str | None = None
    line_count: int
    truncated: bool = False
    content: str
