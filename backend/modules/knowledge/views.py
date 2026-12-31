from core.dispatch import dispatch
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from modules.gateway.catalog import effective_models
from modules.knowledge.ingestion.registry import register_document
from modules.knowledge.models import Document, DocumentVersion, Page


class VersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentVersion
        fields = ["id", "version", "filename", "status", "error", "is_current", "page_count", "embedding_model",
                  "index_stats", "created_at", "file_key"]


class DocumentSerializer(serializers.ModelSerializer):
    current_version = VersionSerializer(read_only=True)
    versions_count = serializers.IntegerField(source="versions.count", read_only=True)

    class Meta:
        model = Document
        fields = ["id", "title", "doc_type", "source_type", "metadata", "current_version", "versions_count", "created_at"]


class PageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Page
        fields = ["id", "number", "text", "ocr_text", "caption", "image_key", "is_scanned", "has_table", "has_figure",
                  "complexity", "width", "height"]


class DocumentViewSet(viewsets.ModelViewSet):
    serializer_class = DocumentSerializer
    http_method_names = ["get", "delete", "post"]

    def get_queryset(self):
        qs = Document.objects.filter(tenant=self.request.tenant).select_related("current_version")
        if t := self.request.query_params.get("doc_type"):
            qs = qs.filter(doc_type=t)
        if self.request.query_params.get("failed") == "true":
            qs = qs.filter(current_version__status=DocumentVersion.Status.FAILED)
        if q := self.request.query_params.get("q"):
            qs = qs.filter(title__icontains=q)
        return qs

    def create(self, request, *args, **kwargs):
        return Response({"detail": "use /api/knowledge/upload/"}, status=405)

    @action(detail=True)
    def versions(self, request, pk=None):
        return Response(VersionSerializer(self.get_object().versions.all(), many=True).data)

    @action(detail=True)
    def pages(self, request, pk=None):
        doc = self.get_object()
        vid = request.query_params.get("version")
        version = doc.versions.get(id=vid) if vid else doc.current_version
        if not version:
            return Response([])
        return Response(PageSerializer(version.pages.all(), many=True).data)

    @action(detail=True, methods=["post"])
    def reingest(self, request, pk=None):
        doc = self.get_object()
        v = doc.versions.order_by("-version").first()
        dispatch("modules.knowledge.tasks.ingest_version_task", str(v.id))
        return Response({"version_id": str(v.id)}, status=202)

    def perform_destroy(self, instance):
        from modules.knowledge.vectorstore import get_vector_store

        for v in instance.versions.all():
            for coll in ("chunks", "pages_visual", "chunks_colbert", "pages_colpali"):
                get_vector_store().delete(coll, filters={"version_id": str(v.id)})
        instance.delete()
        from modules.knowledge.ingestion.pipeline import bump_corpus_version

        bump_corpus_version(self.request.tenant)


class UploadView(APIView):
    parser_classes = [MultiPartParser]

    def post(self, request):
        f = request.FILES.get("file")
        if not f:
            return Response({"detail": "file is required"}, status=400)
        title = request.data.get("title") or f.name.rsplit(".", 1)[0]
        vid = register_document(title=title, data=f.read(), filename=f.name, doc_type=request.data.get("doc_type", "manual"),
                                source_type="upload", tenant=request.tenant, ingest=True)
        if vid is None:
            return Response({"detail": "identical content already registered for this title"}, status=status.HTTP_200_OK)
        return Response({"version_id": vid}, status=202)


class SearchView(APIView):
    def post(self, request):
        from modules.knowledge.retrieval.service import search

        d = request.data
        query = str(d.get("query", "")).strip()
        if not query:
            return Response({"detail": "query is required"}, status=400)
        models = effective_models(request.user, d.get("models"))
        res = search(query, tenant=request.tenant, retrievers=d.get("retrievers"), k=int(d.get("k", 8)),
                     rerank_strategy=d.get("rerank", "none"), models=models)
        return Response(res.to_dict())


class RetrieverInfoView(APIView):
    def get(self, request):
        from modules.knowledge.retrieval.rerank import RERANKERS
        from modules.knowledge.retrieval.retrievers import available_retrievers

        return Response({"retrievers": available_retrievers(), "rerankers": RERANKERS})


class GraphNeighborsView(APIView):
    def get(self, request):
        from modules.knowledge.graph.store import get_graph_store

        key = request.query_params.get("key")
        g = get_graph_store()
        if not key:
            labels = request.query_params.get("labels", "Service,Team,Component").split(",")
            return Response(g.overview(request.tenant, labels, int(request.query_params.get("limit", 200))))
        return Response(g.neighbors(request.tenant, key, int(request.query_params.get("depth", 1)),
                                    int(request.query_params.get("limit", 80))))


class GraphSyncView(APIView):
    def post(self, request):
        from modules.knowledge.graph.sync import sync_graph

        return Response(sync_graph(request.tenant))


class SimilarIncidentsView(APIView):
    def post(self, request):
        from modules.knowledge.incident_index import similar_incidents

        text = str(request.data.get("text", ""))
        return Response(similar_incidents(text, request.tenant, int(request.data.get("k", 5)), request.data.get("exclude")))
