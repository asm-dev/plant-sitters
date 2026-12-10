from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from tasks.models import Task
from users.models import User


class TaskApiTestCase(APITestCase):
    def setUp(self):
        self.requester = User.objects.create_user(
            username="requester", password="pass", is_requester=True
        )
        self.plantsitter = User.objects.create_user(
            username="sitter", password="pass", is_plantsitter=True
        )
        self.task = Task.objects.create(
            title="Water ferns", description="Twice a week", requester=self.requester
        )
        self.client.force_authenticate(self.requester)


class TaskModelTests(TaskApiTestCase):
    def test_new_task_defaults_to_pending_and_not_completed(self):
        self.assertEqual(self.task.status, "pending")
        self.assertFalse(self.task.is_completed)
        self.assertIsNone(self.task.plantsitter)

    def test_str_returns_title(self):
        self.assertEqual(str(self.task), "Water ferns")


class TaskAuthenticationTests(TaskApiTestCase):
    def test_returns_401_when_listing_tasks_without_credentials(self):
        self.client.force_authenticate(None)
        response = self.client.get(reverse("task-list-create"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_returns_token_for_valid_credentials(self):
        self.client.force_authenticate(None)
        response = self.client.post(
            reverse("api_token_auth"), {"username": "sitter", "password": "pass"}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("token", response.data)


class TaskCrudTests(TaskApiTestCase):
    def test_lists_tasks(self):
        response = self.client.get(reverse("task-list-create"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def test_creates_task(self):
        response = self.client.post(
            reverse("task-list-create"),
            {"title": "Feed cat", "description": "Daily", "requester": self.requester.id},
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Task.objects.filter(title="Feed cat").exists())

    def test_returns_400_when_creating_task_without_title(self):
        response = self.client.post(
            reverse("task-list-create"),
            {"description": "Daily", "requester": self.requester.id},
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("title", response.data)

    def test_rejects_invalid_status(self):
        response = self.client.patch(
            reverse("task-retrieve-update", args=[self.task.id]), {"status": "bogus"}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_updates_task_status(self):
        response = self.client.patch(
            reverse("task-retrieve-update", args=[self.task.id]),
            {"status": "completed"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, "completed")

    def test_returns_404_when_updating_missing_task(self):
        response = self.client.patch(
            reverse("task-retrieve-update", args=[9999]), {"status": "completed"}
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_requester_can_delete_own_task(self):
        response = self.client.delete(
            reverse("task-retrieve-destroy", args=[self.task.id])
        )
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Task.objects.filter(id=self.task.id).exists())

    def test_returns_403_when_non_owner_deletes_task(self):
        self.client.force_authenticate(self.plantsitter)
        response = self.client.delete(
            reverse("task-retrieve-destroy", args=[self.task.id])
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Task.objects.filter(id=self.task.id).exists())

    def test_superuser_can_delete_any_task(self):
        admin = User.objects.create_superuser(username="admin", password="pass")
        self.client.force_authenticate(admin)
        response = self.client.delete(
            reverse("task-retrieve-destroy", args=[self.task.id])
        )
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_custom_view_excludes_completed_tasks(self):
        Task.objects.create(
            title="Done", description="x", requester=self.requester, is_completed=True
        )
        response = self.client.get(reverse("task-custom"))
        self.assertEqual([t["title"] for t in response.data], ["Water ferns"])


class UserTasksTests(TaskApiTestCase):
    def test_returns_only_tasks_posted_by_the_user(self):
        Task.objects.create(
            title="Other", description="x", requester=self.plantsitter
        )
        response = self.client.get(reverse("user_tasks", args=[self.requester.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([t["title"] for t in response.data], ["Water ferns"])

    def test_returns_empty_list_for_user_without_tasks(self):
        response = self.client.get(reverse("user_tasks", args=[self.plantsitter.id]))
        self.assertEqual(response.data, [])


class LinkTaskToPlantsitterTests(TaskApiTestCase):
    def url(self, task_id, user_id):
        return reverse("link_task_to_plantsitter", args=[task_id, user_id])

    def test_links_plantsitter_to_task(self):
        response = self.client.post(self.url(self.task.id, self.plantsitter.id))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.task.refresh_from_db()
        self.assertEqual(self.task.plantsitter, self.plantsitter)

    def test_returns_400_when_user_is_not_a_plantsitter(self):
        response = self.client.post(self.url(self.task.id, self.requester.id))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"], "User is not a plantsitter")
        self.task.refresh_from_db()
        self.assertIsNone(self.task.plantsitter)

    def test_returns_404_when_task_does_not_exist(self):
        response = self.client.post(self.url(9999, self.plantsitter.id))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.data["error"], "Task not found")

    def test_returns_404_when_user_does_not_exist(self):
        response = self.client.post(self.url(self.task.id, 9999))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.data["error"], "User not found")

    def test_returns_405_for_get_requests(self):
        response = self.client.get(self.url(self.task.id, self.plantsitter.id))
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)


class UserGroupSignalTests(TaskApiTestCase):
    def test_plantsitter_is_added_to_plantsitter_group(self):
        self.assertTrue(self.plantsitter.groups.filter(name="Plantsitter").exists())
        self.assertFalse(self.plantsitter.groups.filter(name="Requester").exists())

    def test_requester_is_added_to_requester_group(self):
        self.assertTrue(self.requester.groups.filter(name="Requester").exists())

    def test_groups_get_expected_task_permissions(self):
        requester_perms = set(
            Group.objects.get(name="Requester").permissions.values_list(
                "codename", flat=True
            )
        )
        plantsitter_perms = set(
            Group.objects.get(name="Plantsitter").permissions.values_list(
                "codename", flat=True
            )
        )
        self.assertEqual(requester_perms, {"add_task", "view_task", "delete_task"})
        self.assertEqual(plantsitter_perms, {"view_task"})
