from apps.core.uploads import IMAGE_EXTENSIONS, validate_upload
from . import models
from rest_framework import serializers

class CertificateTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = models.CertificateTemplate
        fields = ['id', 'template_name', 'template_file']

    def validate_template_file(self, value):
        return validate_upload(value, IMAGE_EXTENSIONS + ("pdf",), "Certificate template")
        
class CertificateSerializer(serializers.ModelSerializer):
    class Meta:
        model = models.Certificate
        fields = ['id', 'certificate_id', 'full_name', 'event', 'event_title', 'is_project_completed', 'issued_at']
        read_only_fields = ['event_title']


class CertificateVerificationSerializer(serializers.ModelSerializer):
    """Minimal public view of one certificate (no internal IDs or storage details)."""
    event_title = serializers.SerializerMethodField()
    president_name = serializers.SerializerMethodField()
    president_signature_url = serializers.SerializerMethodField()

    class Meta:
        model = models.Certificate
        fields = [
            'certificate_id',
            'full_name',
            'event_title',
            'is_project_completed',
            'issued_at',
            'president_name',
            'president_signature_url',
        ]
        read_only_fields = fields

    def get_event_title(self, obj):
        return obj.event_title or (obj.event.title if obj.event_id else "")

    def _get_president_membership(self, obj):
        if not obj.event_id or not obj.event or not obj.event.tenure_id or not obj.event.tenure:
            return None
        tenure = obj.event.tenure
        memberships = list(tenure.memberships.all())
        president = next(
            (m for m in memberships if m.designation and m.designation.strip().lower() == 'president'),
            None
        )
        if not president:
            president = next((m for m in memberships if m.order == 1), None)
        return president

    def get_president_name(self, obj):
        pres = self._get_president_membership(obj)
        if pres:
            return pres.member_name or None
        return None

    def get_president_signature_url(self, obj):
        if not obj.event_id or not obj.event or not obj.event.tenure_id or not obj.event.tenure:
            return None
        tenure = obj.event.tenure
        if not tenure.signature:
            return None
        url = tenure.signature.url
        request = self.context.get('request')
        if request and not url.startswith(('http://', 'https://')):
            return request.build_absolute_uri(url)
        return url


class BulkStatusSerializer(serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.UUIDField(),
        min_length=1,
        error_messages={'min_length': 'At least one certificate ID is required.'}
    )
    is_project_completed = serializers.BooleanField()
