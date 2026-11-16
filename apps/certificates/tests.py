from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status
from apps.users.models import User
from apps.tenure.models import Tenure, Member, TenureMembership
from apps.events.models import Event
from apps.certificates.models import Certificate


class DataPreservationAndCertificateTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.superadmin = User.objects.create_superuser(
            username="superadmin", email="superadmin@csitabmc.org", password="Password123!", role="superadmin"
        )
        self.operations = User.objects.create_user(
            username="operations", email="ops@csitabmc.org", password="Password123!", role="operations"
        )
        self.blog_user = User.objects.create_user(
            username="bloguser", email="blog@csitabmc.org", password="Password123!", role="blog"
        )

        self.tenure = Tenure.objects.create(
            name="2025-2026 Executive Committee",
            slug="2025-2026-executive-committee",
            start_date=timezone.now().date(),
            end_date=timezone.now().date(),
        )

        self.event = Event.objects.create(
            tenure=self.tenure,
            title="Django Advanced Workshop",
            slug="django-advanced-workshop",
            description="Deep dive into Django and DRF",
            date=timezone.now(),
        )

    def test_tenure_deletion_preserves_event(self):
        """Deleting a Tenure must set Event.tenure to NULL without deleting the Event."""
        event_id = self.event.id
        self.tenure.delete()

        # Reload event
        self.event.refresh_from_db()
        self.assertEqual(self.event.id, event_id)
        self.assertIsNone(self.event.tenure)
        self.assertEqual(self.event.title, "Django Advanced Workshop")

    def test_event_deletion_preserves_certificate_and_snapshots_title(self):
        """Deleting an Event must set Certificate.event to NULL and preserve event_title snapshot."""
        cert = Certificate.objects.create(
            full_name="Aayush Sharma",
            event=self.event,
            is_project_completed=True,
        )
        self.assertEqual(cert.event_title, "Django Advanced Workshop")

        cert_id = cert.id
        # Delete event
        self.event.delete()

        cert.refresh_from_db()
        self.assertEqual(cert.id, cert_id)
        self.assertIsNone(cert.event)
        self.assertEqual(cert.event_title, "Django Advanced Workshop")
        self.assertIn("Django Advanced Workshop", str(cert))

    def test_certificate_api_authorization(self):
        """Operations and Blog roles are blocked; Superadmin can issue certificate."""
        payload = {
            "full_name": "Test Participant",
            "event": self.event.id,
            "is_project_completed": True,
        }

        # Blog user blocked from issuing certificate
        self.client.force_authenticate(user=self.blog_user)
        res = self.client.post("/api/v1/certificates/", payload)
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        # Operations user blocked from issuing certificate (certificate role removed)
        self.client.force_authenticate(user=self.operations)
        res = self.client.post("/api/v1/certificates/", payload)
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        # Superadmin allowed to issue certificate
        self.client.force_authenticate(user=self.superadmin)
        res = self.client.post("/api/v1/certificates/", payload)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Certificate.objects.filter(full_name="Test Participant").exists())

    def test_dynamic_president_and_signature_resolution(self):
        """Historical certificates resolve the president of their event's tenure, never the current president."""
        # 1. Historical 2022 Tenure + President
        tenure_2022 = Tenure.objects.create(
            name="2022-2023 Tenure",
            slug="2022-2023-tenure",
            start_date=timezone.now().date(),
            end_date=timezone.now().date(),
            signature=SimpleUploadedFile("sign_2022.png", b"fake-png-2022", content_type="image/png"),
        )
        member_2022 = Member.objects.create(name="Rabin Sharma", email="rabin@csitabmc.org")
        TenureMembership.objects.create(
            tenure=tenure_2022,
            member=member_2022,
            role_type=TenureMembership.RoleType.EXECUTIVE,
            designation="President",
            order=1,
        )
        event_2022 = Event.objects.create(
            tenure=tenure_2022,
            title="2022 Git Workshop",
            slug="2022-git-workshop",
            description="Git workshop 2022",
            date=timezone.now(),
        )
        cert_2022 = Certificate.objects.create(
            full_name="Student 2022",
            event=event_2022,
            is_project_completed=True,
        )

        # 2. Modern 2025 Tenure + President
        tenure_2025 = Tenure.objects.create(
            name="2025-2026 Tenure",
            slug="2025-2026-tenure",
            start_date=timezone.now().date(),
            end_date=timezone.now().date(),
            signature=SimpleUploadedFile("sign_2025.png", b"fake-png-2025", content_type="image/png"),
        )
        member_2025 = Member.objects.create(name="Nischal Panthi", email="nischal@csitabmc.org")
        TenureMembership.objects.create(
            tenure=tenure_2025,
            member=member_2025,
            role_type=TenureMembership.RoleType.EXECUTIVE,
            designation="President",
            order=1,
        )
        event_2025 = Event.objects.create(
            tenure=tenure_2025,
            title="2025 AI Bootcamp",
            slug="2025-ai-bootcamp",
            description="AI Bootcamp 2025",
            date=timezone.now(),
        )
        cert_2025 = Certificate.objects.create(
            full_name="Student 2025",
            event=event_2025,
            is_project_completed=True,
        )

        # 3. Public verify call for 2022 certificate
        res_2022 = self.client.get(f"/api/v1/certificates/verify/{cert_2022.certificate_id}/")
        self.assertEqual(res_2022.status_code, status.HTTP_200_OK)
        data_2022 = res_2022.json()["certificate"]
        self.assertEqual(data_2022["president_name"], "Rabin Sharma")
        self.assertIn("president_signatures", data_2022["president_signature_url"])
        self.assertTrue(data_2022["president_signature_url"].endswith(".png"))
        self.assertNotEqual(data_2022["president_name"], "Nischal Panthi")

        # 4. Public verify call for 2025 certificate
        res_2025 = self.client.get(f"/api/v1/certificates/verify/{cert_2025.certificate_id}/")
        self.assertEqual(res_2025.status_code, status.HTTP_200_OK)
        data_2025 = res_2025.json()["certificate"]
        self.assertEqual(data_2025["president_name"], "Nischal Panthi")
        self.assertIn("president_signatures", data_2025["president_signature_url"])
        self.assertTrue(data_2025["president_signature_url"].endswith(".png"))

    def test_certificate_without_tenure_or_president(self):
        """Certificate without tenure or president assignment returns None gracefully without error."""
        cert = Certificate.objects.create(
            full_name="Orphan Event Participant",
            event_title="External Hackathon",
            is_project_completed=True,
        )
        res = self.client.get(f"/api/v1/certificates/verify/{cert.certificate_id}/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.json()["certificate"]
        self.assertIsNone(data["president_name"])
        self.assertIsNone(data["president_signature_url"])
