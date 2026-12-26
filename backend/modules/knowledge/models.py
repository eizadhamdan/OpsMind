import uuid

from django.db import models

from core.models import TenantModel


class Document(TenantModel):
    title = models.CharField(max_length=300)
    doc_type = models.CharField(max_length=48, default="manual")
    source_type = models.CharField(max_length=24, default="upload")  # synthetic | public | upload
    metadata = models.JSONField(default=dict, blank=True)
    current_version = models.ForeignKey("DocumentVersion", null=True, blank=True, on_delete=models.SET_NULL,
                                        related_name="+")

    class Meta:
        unique_together = ("tenant", "title")
        ordering = ["title"]


class DocumentVersion(TenantModel):
    class Status(models.TextChoices):
        PENDING = "pending"
        PROCESSING = "processing"
        INDEXED = "indexed"
        FAILED = "failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="versions")
    version = models.IntegerField()
    sha256 = models.CharField(max_length=64)
    file_key = models.CharField(max_length=500)
    filename = models.CharField(max_length=300)
    mime = models.CharField(max_length=100)
    page_count = models.IntegerField(default=0)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    error = models.TextField(blank=True, default="")
    is_current = models.BooleanField(default=False)
    embedding_model = models.CharField(max_length=96, blank=True, default="")
    index_stats = models.JSONField(default=dict, blank=True)

    class Meta:
        unique_together = ("document", "version")
        ordering = ["-version"]


class Page(TenantModel):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="pages")
    version = models.ForeignKey(DocumentVersion, on_delete=models.CASCADE, related_name="pages")
    number = models.IntegerField()  # 1-based
    text = models.TextField(blank=True, default="")
    ocr_text = models.TextField(blank=True, default="")
    caption = models.TextField(blank=True, default="")
    image_key = models.CharField(max_length=500, blank=True, default="")
    width = models.FloatField(default=0)
    height = models.FloatField(default=0)
    is_scanned = models.BooleanField(default=False)
    has_table = models.BooleanField(default=False)
    has_figure = models.BooleanField(default=False)
    complexity = models.CharField(max_length=16, default="text")  # text | table | diagram | scanned

    class Meta:
        unique_together = ("version", "number")
        ordering = ["number"]

    @property
    def full_text(self) -> str:
        return "\n".join(t for t in (self.text, self.ocr_text, self.caption) if t)


class Chunk(TenantModel):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="chunks")
    version = models.ForeignKey(DocumentVersion, on_delete=models.CASCADE, related_name="chunks")
    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name="chunks")
    ordinal = models.IntegerField()
    text = models.TextField()
    source = models.CharField(max_length=16, default="text")  # text | ocr | caption
    bboxes = models.JSONField(default=list, blank=True)  # normalized [x0,y0,x1,y1] highlight regions
    token_estimate = models.IntegerField(default=0)


class GraphNode(models.Model):
    """PostgreSQL fallback graph store (used when NEO4J_ENABLED=false)."""

    tenant = models.CharField(max_length=64, default="default", db_index=True)
    key = models.CharField(max_length=200)
    label = models.CharField(max_length=48)
    props = models.JSONField(default=dict)

    class Meta:
        unique_together = ("tenant", "key")


class GraphEdge(models.Model):
    tenant = models.CharField(max_length=64, default="default", db_index=True)
    src = models.CharField(max_length=200, db_index=True)
    dst = models.CharField(max_length=200, db_index=True)
    rel = models.CharField(max_length=48)
    props = models.JSONField(default=dict)

    class Meta:
        unique_together = ("tenant", "src", "dst", "rel")
