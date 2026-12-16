from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from users.models import User


class UserApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="ana", email="ana@example.com", password="pass", is_requester=True
        )
        self.sitter = User.objects.create_user(
            username="bob", email="bob@example.com", password="pass", is_plantsitter=True
        )
        self.client.force_authenticate(self.user)

    def test_returns_401_without_credentials(self):
        self.client.force_authenticate(None)
        response = self.client.get(reverse("user-list-create"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_str_returns_username(self):
        self.assertEqual(str(self.user), "ana")

    def test_user_list_does_not_expose_password(self):
        response = self.client.get(reverse("user-list-create"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        for item in response.data:
            self.assertNotIn("password", item)

    def test_filters_users_by_is_plantsitter(self):
        response = self.client.get(reverse("user-list-create"), {"is_plantsitter": "true"})
        self.assertEqual([u["username"] for u in response.data], ["bob"])

    def test_searches_users_by_email(self):
        response = self.client.get(reverse("user-list-create"), {"search": "ana@"})
        self.assertEqual([u["username"] for u in response.data], ["ana"])

    def test_active_users_excludes_inactive_users(self):
        self.sitter.is_active = False
        self.sitter.save()
        response = self.client.get(reverse("active-users"))
        self.assertEqual([u["username"] for u in response.data], ["ana"])

    def test_returns_400_when_creating_user_without_username(self):
        response = self.client.post(reverse("user-list-create"), {"email": "x@example.com"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_updates_user(self):
        response = self.client.patch(
            reverse("user-update", args=[self.user.id]), {"email": "new@example.com"}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "new@example.com")

    def test_returns_404_when_deleting_missing_user(self):
        response = self.client.delete(reverse("user-delete", args=[9999]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_deletes_user(self):
        response = self.client.delete(reverse("user-delete", args=[self.sitter.id]))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(User.objects.filter(id=self.sitter.id).exists())
