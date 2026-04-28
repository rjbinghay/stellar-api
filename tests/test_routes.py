import json
import unittest
from io import BytesIO
from unittest.mock import patch

from PIL import Image

from app import create_app
from app.config import Config
from app.extensions import db_session
from app.models import RawgGame, RawgGameChildItem, RawgGameDetail, RawgGenre, WishlistItem


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key"
    JWT_SECRET_KEY = "test-jwt-secret-at-least-32-chars"
    JWT_ACCESS_EXPIRES_MINUTES = 15
    JWT_REFRESH_EXPIRES_DAYS = 7
    CORS_ORIGINS = ["http://localhost:5173"]
    RAWG_BASE_URL = "https://api.rawg.io/api"
    RAWG_API_KEY = "test-rawg-key"


class RouteTestCase(unittest.TestCase):
    def setUp(self):
        class AppConfig(TestConfig):
            SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"

        db_session.remove()
        self.app = create_app(AppConfig)
        self.client = self.app.test_client()

    def tearDown(self):
        db_session.remove()

    def _register_user(self, email="test.user@example.com", password="secret123"):
        return self.client.post(
            "/users/register",
            json={
                "firstname": "Test",
                "lastname": "User",
                "email": email,
                "password": password,
                "date_of_birth": "1990-01-01",
            },
        )

    def _avatar_upload(self):
        image_io = BytesIO()
        Image.new("RGB", (80, 60), color="navy").save(image_io, format="PNG")
        image_io.seek(0)
        return image_io

    def _stored_game(self, rawg_id=3498, name="Grand Theft Auto V"):
        payload = {
            "id": rawg_id,
            "slug": name.lower().replace(" ", "-"),
            "name": name,
            "released": "2013-09-17",
            "background_image": "https://example.com/game.jpg",
            "metacritic": 92,
            "genres": [{"id": 4, "name": "Action", "slug": "action"}],
            "parent_platforms": [{"platform": {"id": 1, "name": "PC", "slug": "pc"}}],
            "short_screenshots": [{"id": 1, "image": "https://example.com/shot.jpg"}],
        }
        db_session.add(
            RawgGame(
                rawg_id=rawg_id,
                slug=payload["slug"],
                name=name,
                raw_json=json.dumps(payload),
            )
        )
        db_session.commit()
        return payload

    def test_health_route(self):
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "ok"})

    def test_register_user_route_creates_user_and_sets_auth_cookies(self):
        response = self._register_user()
        payload = response.get_json()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(payload["email"], "test.user@example.com")
        self.assertEqual(payload["firstname"], "Test")
        self.assertEqual(payload["lastname"], "User")
        self.assertEqual(payload["date_of_birth"], "1990-01-01")
        self.assertEqual(payload["token_type"], "bearer")
        self.assertIn("access_token", payload)
        self.assertIn("access_token=", response.headers.getlist("Set-Cookie")[0])
        self.assertTrue(
            any("refresh_token=" in cookie for cookie in response.headers.getlist("Set-Cookie"))
        )

    def test_register_user_route_validates_required_fields(self):
        response = self.client.post("/users/register", json={"email": "missing@example.com"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("Missing required fields", response.get_json()["detail"])

    def test_register_user_route_validates_date_format(self):
        response = self.client.post(
            "/users/register",
            json={
                "firstname": "Test",
                "lastname": "User",
                "email": "date@example.com",
                "password": "secret123",
                "date_of_birth": "01-01-1990",
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json(), {"detail": "date_of_birth must be YYYY-MM-DD"})

    def test_register_user_route_rejects_duplicate_email(self):
        first_response = self._register_user()
        duplicate_response = self._register_user()

        self.assertEqual(first_response.status_code, 201)
        self.assertEqual(duplicate_response.status_code, 409)
        self.assertEqual(duplicate_response.get_json(), {"detail": "Email already registered"})

    def test_login_user_route_returns_access_token_and_sets_cookies(self):
        self._register_user(email="login@example.com", password="secret123")

        response = self.client.post(
            "/users/login",
            json={"email": "login@example.com", "password": "secret123"},
        )
        payload = response.get_json()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["message"], "Login successful")
        self.assertEqual(payload["token_type"], "bearer")
        self.assertIn("access_token", payload)
        self.assertTrue(
            any("refresh_token=" in cookie for cookie in response.headers.getlist("Set-Cookie"))
        )

    def test_login_user_route_validates_credentials(self):
        self._register_user(email="wrong-password@example.com", password="secret123")

        missing_response = self.client.post("/users/login", json={"email": "missing@example.com"})
        invalid_response = self.client.post(
            "/users/login",
            json={"email": "wrong-password@example.com", "password": "bad-password"},
        )

        self.assertEqual(missing_response.status_code, 400)
        self.assertEqual(
            missing_response.get_json(), {"detail": "Missing required fields: email, password"}
        )
        self.assertEqual(invalid_response.status_code, 401)
        self.assertEqual(invalid_response.get_json(), {"detail": "Invalid email or password"})

    def test_current_user_route_requires_authentication(self):
        response = self.client.get("/users/me")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            response.get_json(), {"detail": "Missing or invalid Authorization header"}
        )

    def test_current_user_route_returns_authenticated_user(self):
        register_response = self._register_user(email="me@example.com")
        access_token = register_response.get_json()["access_token"]

        response = self.client.get(
            "/users/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {
                "id": "1",
                "email": "me@example.com",
                "firstname": "Test",
                "lastname": "User",
                "date_of_birth": "1990-01-01",
                "biography": "",
                "avatar_updated_at": None,
            },
        )

    def test_update_current_user_route_updates_profile_fields(self):
        register_response = self._register_user(email="patch@example.com")
        access_token = register_response.get_json()["access_token"]

        response = self.client.patch(
            "/users/me",
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "firstname": "Patched",
                "lastname": "Player",
                "date_of_birth": "1995-07-08",
                "biography": "Loves strategy games.",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {
                "id": "1",
                "email": "patch@example.com",
                "firstname": "Patched",
                "lastname": "Player",
                "date_of_birth": "1995-07-08",
                "biography": "Loves strategy games.",
                "avatar_updated_at": None,
            },
        )

        me_response = self.client.get(
            "/users/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        self.assertEqual(me_response.get_json()["firstname"], "Patched")
        self.assertEqual(me_response.get_json()["date_of_birth"], "1995-07-08")
        self.assertEqual(me_response.get_json()["biography"], "Loves strategy games.")

    def test_update_current_user_avatar_resizes_and_stores_image(self):
        register_response = self._register_user(email="avatar@example.com")
        access_token = register_response.get_json()["access_token"]

        response = self.client.patch(
            "/users/me/avatar",
            headers={"Authorization": f"Bearer {access_token}"},
            data={"avatar": (self._avatar_upload(), "avatar.png")},
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(response.get_json()["avatar_updated_at"])

        avatar_response = self.client.get(
            "/users/me/avatar",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        self.assertEqual(avatar_response.status_code, 200)
        self.assertEqual(avatar_response.content_type, "image/jpeg")

        resized = Image.open(BytesIO(avatar_response.data))
        self.assertEqual(resized.size, (40, 30))

    def test_update_current_user_avatar_validates_upload(self):
        register_response = self._register_user(email="bad-avatar@example.com")
        access_token = register_response.get_json()["access_token"]

        missing_response = self.client.patch(
            "/users/me/avatar",
            headers={"Authorization": f"Bearer {access_token}"},
            data={},
            content_type="multipart/form-data",
        )
        invalid_response = self.client.patch(
            "/users/me/avatar",
            headers={"Authorization": f"Bearer {access_token}"},
            data={"avatar": (BytesIO(b"not image data"), "avatar.txt")},
            content_type="multipart/form-data",
        )

        self.assertEqual(missing_response.status_code, 400)
        self.assertEqual(missing_response.get_json(), {"detail": "Avatar file is required"})
        self.assertEqual(invalid_response.status_code, 400)
        self.assertEqual(
            invalid_response.get_json(),
            {"detail": "Avatar must be a JPG, PNG, or WebP image"},
        )

    def test_current_user_avatar_returns_404_when_missing(self):
        register_response = self._register_user(email="no-avatar@example.com")
        access_token = register_response.get_json()["access_token"]

        response = self.client.get(
            "/users/me/avatar",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json(), {"detail": "Avatar not found"})

    def test_update_current_user_route_rejects_invalid_payload(self):
        register_response = self._register_user(email="bad-patch@example.com")
        access_token = register_response.get_json()["access_token"]

        bad_date_response = self.client.patch(
            "/users/me",
            headers={"Authorization": f"Bearer {access_token}"},
            json={"date_of_birth": "08-07-1995"},
        )
        unsupported_response = self.client.patch(
            "/users/me",
            headers={"Authorization": f"Bearer {access_token}"},
            json={"email": "nope@example.com"},
        )

        self.assertEqual(bad_date_response.status_code, 400)
        self.assertEqual(
            bad_date_response.get_json(),
            {"detail": "date_of_birth must be YYYY-MM-DD"},
        )
        self.assertEqual(unsupported_response.status_code, 400)
        self.assertEqual(
            unsupported_response.get_json(),
            {"detail": "Unsupported fields: email"},
        )

    def test_update_current_user_password_changes_password(self):
        register_response = self._register_user(
            email="password-change@example.com",
            password="secret123",
        )
        access_token = register_response.get_json()["access_token"]

        response = self.client.patch(
            "/users/me/password",
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "current_password": "secret123",
                "new_password": "newsecret123",
            },
        )

        old_login_response = self.client.post(
            "/users/login",
            json={"email": "password-change@example.com", "password": "secret123"},
        )
        new_login_response = self.client.post(
            "/users/login",
            json={"email": "password-change@example.com", "password": "newsecret123"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"message": "Password updated"})
        self.assertEqual(old_login_response.status_code, 401)
        self.assertEqual(new_login_response.status_code, 200)

    def test_update_current_user_password_validates_payload(self):
        register_response = self._register_user(
            email="bad-password-change@example.com",
            password="secret123",
        )
        access_token = register_response.get_json()["access_token"]

        missing_response = self.client.patch(
            "/users/me/password",
            headers={"Authorization": f"Bearer {access_token}"},
            json={"current_password": "secret123"},
        )
        wrong_current_response = self.client.patch(
            "/users/me/password",
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "current_password": "wrong-secret",
                "new_password": "newsecret123",
            },
        )
        short_password_response = self.client.patch(
            "/users/me/password",
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "current_password": "secret123",
                "new_password": "short",
            },
        )
        same_password_response = self.client.patch(
            "/users/me/password",
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "current_password": "secret123",
                "new_password": "secret123",
            },
        )
        unsupported_response = self.client.patch(
            "/users/me/password",
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "current_password": "secret123",
                "new_password": "newsecret123",
                "email": "nope@example.com",
            },
        )

        self.assertEqual(missing_response.status_code, 400)
        self.assertEqual(
            missing_response.get_json(),
            {"detail": "Missing required fields: current_password, new_password"},
        )
        self.assertEqual(wrong_current_response.status_code, 401)
        self.assertEqual(
            wrong_current_response.get_json(),
            {"detail": "Current password is incorrect"},
        )
        self.assertEqual(short_password_response.status_code, 400)
        self.assertEqual(
            short_password_response.get_json(),
            {"detail": "new_password must be at least 8 characters"},
        )
        self.assertEqual(same_password_response.status_code, 400)
        self.assertEqual(
            same_password_response.get_json(),
            {"detail": "new_password must be different from current_password"},
        )
        self.assertEqual(unsupported_response.status_code, 400)
        self.assertEqual(
            unsupported_response.get_json(),
            {"detail": "Unsupported fields: email"},
        )

    def test_update_current_user_email_changes_email(self):
        register_response = self._register_user(
            email="old-email@example.com",
            password="secret123",
        )
        access_token = register_response.get_json()["access_token"]

        response = self.client.patch(
            "/users/me/email",
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "current_email": "old-email@example.com",
                "new_email": "new-email@example.com",
                "password": "secret123",
            },
        )

        old_login_response = self.client.post(
            "/users/login",
            json={"email": "old-email@example.com", "password": "secret123"},
        )
        new_login_response = self.client.post(
            "/users/login",
            json={"email": "new-email@example.com", "password": "secret123"},
        )
        me_response = self.client.get(
            "/users/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["email"], "new-email@example.com")
        self.assertEqual(old_login_response.status_code, 401)
        self.assertEqual(new_login_response.status_code, 200)
        self.assertEqual(me_response.get_json()["email"], "new-email@example.com")

    def test_update_current_user_email_validates_payload(self):
        self._register_user(email="taken@example.com", password="secret123")
        register_response = self._register_user(
            email="email-change@example.com",
            password="secret123",
        )
        access_token = register_response.get_json()["access_token"]

        missing_response = self.client.patch(
            "/users/me/email",
            headers={"Authorization": f"Bearer {access_token}"},
            json={"current_email": "email-change@example.com"},
        )
        wrong_current_response = self.client.patch(
            "/users/me/email",
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "current_email": "wrong@example.com",
                "new_email": "next@example.com",
                "password": "secret123",
            },
        )
        wrong_password_response = self.client.patch(
            "/users/me/email",
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "current_email": "email-change@example.com",
                "new_email": "next@example.com",
                "password": "wrong-secret",
            },
        )
        invalid_email_response = self.client.patch(
            "/users/me/email",
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "current_email": "email-change@example.com",
                "new_email": "not-an-email",
                "password": "secret123",
            },
        )
        same_email_response = self.client.patch(
            "/users/me/email",
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "current_email": "email-change@example.com",
                "new_email": "email-change@example.com",
                "password": "secret123",
            },
        )
        duplicate_email_response = self.client.patch(
            "/users/me/email",
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "current_email": "email-change@example.com",
                "new_email": "taken@example.com",
                "password": "secret123",
            },
        )
        unsupported_response = self.client.patch(
            "/users/me/email",
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "current_email": "email-change@example.com",
                "new_email": "next@example.com",
                "password": "secret123",
                "firstname": "Nope",
            },
        )

        self.assertEqual(missing_response.status_code, 400)
        self.assertEqual(
            missing_response.get_json(),
            {"detail": "Missing required fields: current_email, new_email, password"},
        )
        self.assertEqual(wrong_current_response.status_code, 400)
        self.assertEqual(
            wrong_current_response.get_json(),
            {"detail": "Current email does not match"},
        )
        self.assertEqual(wrong_password_response.status_code, 401)
        self.assertEqual(
            wrong_password_response.get_json(),
            {"detail": "Password is incorrect"},
        )
        self.assertEqual(invalid_email_response.status_code, 400)
        self.assertEqual(
            invalid_email_response.get_json(),
            {"detail": "new_email must be a valid email address"},
        )
        self.assertEqual(same_email_response.status_code, 400)
        self.assertEqual(
            same_email_response.get_json(),
            {"detail": "new_email must be different from current_email"},
        )
        self.assertEqual(duplicate_email_response.status_code, 409)
        self.assertEqual(
            duplicate_email_response.get_json(),
            {"detail": "Email already registered"},
        )
        self.assertEqual(unsupported_response.status_code, 400)
        self.assertEqual(
            unsupported_response.get_json(),
            {"detail": "Unsupported fields: firstname"},
        )

    def test_users_echo_route_requires_authentication(self):
        unauthenticated_response = self.client.post("/users/echo")
        register_response = self._register_user(email="echo@example.com")
        access_token = register_response.get_json()["access_token"]
        authenticated_response = self.client.post(
            "/users/echo",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        self.assertEqual(unauthenticated_response.status_code, 401)
        self.assertEqual(authenticated_response.status_code, 200)
        self.assertEqual(authenticated_response.get_json(), {"status": "ok"})

    def test_wishlist_routes_add_list_and_remove_games(self):
        game_payload = self._stored_game()
        register_response = self._register_user(email="wishlist@example.com")
        access_token = register_response.get_json()["access_token"]
        headers = {"Authorization": f"Bearer {access_token}"}

        add_response = self.client.post(
            "/users/me/wishlist",
            json={"game_id": 3498},
            headers=headers,
        )
        list_response = self.client.get("/users/me/wishlist", headers=headers)
        delete_response = self.client.delete(
            "/users/me/wishlist/3498",
            headers=headers,
        )
        empty_response = self.client.get("/users/me/wishlist", headers=headers)

        self.assertEqual(add_response.status_code, 200)
        self.assertEqual(add_response.get_json(), game_payload)
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.get_json(), [game_payload])
        self.assertEqual(delete_response.status_code, 200)
        self.assertEqual(delete_response.get_json(), {"message": "Wishlist item removed"})
        self.assertEqual(empty_response.status_code, 200)
        self.assertEqual(empty_response.get_json(), [])

    def test_wishlist_add_is_idempotent(self):
        self._stored_game()
        register_response = self._register_user(email="wishlist.repeat@example.com")
        access_token = register_response.get_json()["access_token"]
        headers = {"Authorization": f"Bearer {access_token}"}

        first_response = self.client.post(
            "/users/me/wishlist",
            json={"game_id": 3498},
            headers=headers,
        )
        second_response = self.client.post(
            "/users/me/wishlist",
            json={"game_id": 3498},
            headers=headers,
        )

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 200)
        self.assertEqual(WishlistItem.query.count(), 1)

    def test_wishlist_routes_require_authentication(self):
        add_response = self.client.post("/users/me/wishlist", json={"game_id": 3498})
        list_response = self.client.get("/users/me/wishlist")
        delete_response = self.client.delete("/users/me/wishlist/3498")

        self.assertEqual(add_response.status_code, 401)
        self.assertEqual(list_response.status_code, 401)
        self.assertEqual(delete_response.status_code, 401)

    def test_wishlist_add_validates_payload(self):
        register_response = self._register_user(email="wishlist.validation@example.com")
        access_token = register_response.get_json()["access_token"]
        headers = {"Authorization": f"Bearer {access_token}"}

        missing_response = self.client.post(
            "/users/me/wishlist",
            json={},
            headers=headers,
        )
        invalid_response = self.client.post(
            "/users/me/wishlist",
            json={"game_id": "abc"},
            headers=headers,
        )
        not_found_response = self.client.post(
            "/users/me/wishlist",
            json={"game_id": 9999},
            headers=headers,
        )

        self.assertEqual(missing_response.status_code, 400)
        self.assertEqual(
            missing_response.get_json(),
            {"detail": "Missing required fields: game_id"},
        )
        self.assertEqual(invalid_response.status_code, 400)
        self.assertEqual(invalid_response.get_json(), {"detail": "game_id must be a number"})
        self.assertEqual(not_found_response.status_code, 404)
        self.assertEqual(not_found_response.get_json(), {"detail": "Game 9999 not found"})

    def test_refresh_route_rotates_refresh_token_cookie(self):
        self._register_user(email="refresh@example.com")

        response = self.client.post("/auth/refresh")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"message": "Token refreshed"})
        self.assertTrue(
            any("refresh_token=" in cookie for cookie in response.headers.getlist("Set-Cookie"))
        )

    def test_refresh_route_requires_refresh_token_cookie(self):
        response = self.client.post("/auth/refresh")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json(), {"detail": "Missing refresh token"})

    def test_logout_route_revokes_refresh_token_and_clears_cookies(self):
        self._register_user(email="logout@example.com")

        response = self.client.post("/auth/logout")
        cookies = response.headers.getlist("Set-Cookie")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"message": "Logged out"})
        self.assertTrue(any("access_token=;" in cookie for cookie in cookies))
        self.assertTrue(any("refresh_token=;" in cookie for cookie in cookies))

    def test_rawg_game_refresh_route_replaces_game_snapshot(self):
        payload = {
            "count": 3,
            "next": "https://api.rawg.io/api/games?page=2&page_size=2",
            "previous": None,
            "results": [
                {
                    "id": 3498,
                    "slug": "grand-theft-auto-v",
                    "name": "Grand Theft Auto V",
                    "released": "2013-09-17",
                    "tba": False,
                    "background_image": "https://example.com/gta.jpg",
                    "rating": 4.47,
                    "rating_top": 5,
                    "ratings_count": 7000,
                    "reviews_text_count": 90,
                    "added": 21000,
                    "added_by_status": {"owned": 12000},
                    "metacritic": 92,
                    "playtime": 74,
                    "suggestions_count": 434,
                    "updated": "2024-01-01T00:00:00Z",
                    "reviews_count": 7200,
                    "saturated_color": "0f0f0f",
                    "dominant_color": "0f0f0f",
                    "esrb_rating": {"id": 4, "name": "Mature"},
                    "platforms": [{"platform": {"id": 4, "name": "PC"}}],
                    "genres": [{"id": 4, "name": "Action"}],
                    "short_screenshots": [
                        {"id": 1, "image": "https://example.com/one.jpg"},
                        {"id": 2, "image": "https://example.com/two.jpg"},
                    ],
                },
                {
                    "id": 3328,
                    "slug": "the-witcher-3-wild-hunt",
                    "name": "The Witcher 3: Wild Hunt",
                    "released": "2015-05-18",
                    "tba": False,
                    "background_image": "https://example.com/witcher.jpg",
                    "rating": 4.66,
                    "rating_top": 5,
                    "ratings_count": 8000,
                    "reviews_text_count": 100,
                    "added": 22000,
                    "added_by_status": {"owned": 13000},
                    "metacritic": 95,
                    "playtime": 46,
                    "suggestions_count": 500,
                    "updated": "2024-01-02T00:00:00Z",
                    "reviews_count": 8200,
                    "saturated_color": "101010",
                    "dominant_color": "101010",
                    "esrb_rating": {"id": 4, "name": "Mature"},
                    "platforms": [],
                    "genres": [],
                    "short_screenshots": [],
                },
            ],
        }
        second_page = {
            "count": 3,
            "next": None,
            "previous": "https://api.rawg.io/api/games?page=1&page_size=2",
            "results": [
                {
                    "id": 4200,
                    "slug": "portal-2",
                    "name": "Portal 2",
                    "released": "2011-04-18",
                    "tba": False,
                    "background_image": "https://example.com/portal2.jpg",
                    "rating": 4.62,
                    "rating_top": 5,
                    "ratings_count": 6500,
                    "reviews_text_count": 70,
                    "added": 19000,
                    "added_by_status": {"owned": 11000},
                    "metacritic": 95,
                    "playtime": 11,
                    "suggestions_count": 250,
                    "updated": "2024-01-03T00:00:00Z",
                    "reviews_count": 6700,
                    "saturated_color": "202020",
                    "dominant_color": "202020",
                    "esrb_rating": {"id": 3, "name": "Teen"},
                    "platforms": [],
                    "genres": [],
                    "short_screenshots": [],
                }
            ],
        }

        with patch("app.games_service.fetch_games", return_value=payload), patch(
            "app.games_service.fetch_absolute_url", return_value=second_page
        ):
            response = self.client.post("/rawg/game-refresh")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"message": "RAWG games refreshed", "inserted": 3})
        self.assertEqual(RawgGame.query.count(), 3)
        self.assertEqual(RawgGameChildItem.query.count(), 4)
        self.assertEqual(RawgGame.query.first().rawg_id, 3498)

    def test_rawg_genre_refresh_route_replaces_genre_snapshot(self):
        payload = {
            "count": 2,
            "next": None,
            "previous": None,
            "results": [
                {
                    "id": 4,
                    "name": "Action",
                    "slug": "action",
                    "games_count": 191587,
                    "image_background": "https://example.com/action.jpg",
                },
                {
                    "id": 51,
                    "name": "Indie",
                    "slug": "indie",
                    "games_count": 78000,
                    "image_background": "https://example.com/indie.jpg",
                },
            ],
        }

        with patch("app.games_service.fetch_genres", return_value=payload):
            response = self.client.post("/rawg/genre-refresh")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"message": "RAWG genres refreshed", "inserted": 2})
        self.assertEqual(RawgGenre.query.count(), 2)
        self.assertEqual(RawgGenre.query.order_by(RawgGenre.rawg_id.asc()).first().slug, "action")

    def test_local_games_route_returns_stored_rawg_json(self):
        payload = {
            "count": 1,
            "next": None,
            "previous": None,
            "results": [
                {
                    "id": 3498,
                    "slug": "grand-theft-auto-v",
                    "name": "Grand Theft Auto V",
                    "released": "2013-09-17",
                    "tba": False,
                    "background_image": "https://example.com/gta.jpg",
                    "rating": 4.47,
                    "rating_top": 5,
                    "ratings": [],
                    "ratings_count": 7000,
                    "reviews_text_count": 90,
                    "added": 21000,
                    "added_by_status": {"owned": 12000},
                    "metacritic": 92,
                    "playtime": 74,
                    "suggestions_count": 434,
                    "updated": "2024-01-01T00:00:00Z",
                    "reviews_count": 7200,
                    "saturated_color": "0f0f0f",
                    "dominant_color": "0f0f0f",
                    "platforms": [],
                    "parent_platforms": [],
                    "genres": [],
                    "stores": [],
                    "tags": [],
                    "esrb_rating": {"id": 4, "name": "Mature"},
                    "short_screenshots": [],
                }
            ],
        }

        with patch("app.games_service.fetch_games", return_value=payload):
            refresh_response = self.client.post("/rawg/game-refresh")

        response = self.client.get("/rawg/games")

        self.assertEqual(refresh_response.status_code, 200)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            [
                {
                    "id": 3498,
                    "slug": "grand-theft-auto-v",
                    "name": "Grand Theft Auto V",
                    "released": "2013-09-17",
                    "tba": False,
                    "background_image": "https://example.com/gta.jpg",
                    "rating": 4.47,
                    "rating_top": 5,
                    "ratings": [],
                    "ratings_count": 7000,
                    "reviews_text_count": 90,
                    "added": 21000,
                    "added_by_status": {"owned": 12000},
                    "metacritic": 92,
                    "playtime": 74,
                    "suggestions_count": 434,
                    "updated": "2024-01-01T00:00:00Z",
                    "reviews_count": 7200,
                    "saturated_color": "0f0f0f",
                    "dominant_color": "0f0f0f",
                    "platforms": [],
                    "parent_platforms": [],
                    "genres": [],
                    "stores": [],
                    "tags": [],
                    "esrb_rating": {"id": 4, "name": "Mature"},
                    "short_screenshots": [],
                }
            ],
        )

    def test_game_search_route_returns_matching_stored_games(self):
        payload = {
            "count": 2,
            "next": None,
            "previous": None,
            "results": [
                {
                    "id": 3498,
                    "slug": "grand-theft-auto-v",
                    "name": "Grand Theft Auto V",
                    "released": "2013-09-17",
                    "tba": False,
                    "background_image": "https://example.com/gta.jpg",
                    "rating": 4.47,
                    "rating_top": 5,
                    "ratings": [],
                    "ratings_count": 7000,
                    "reviews_text_count": 90,
                    "added": 21000,
                    "added_by_status": {"owned": 12000},
                    "metacritic": 92,
                    "playtime": 74,
                    "suggestions_count": 434,
                    "updated": "2024-01-01T00:00:00Z",
                    "reviews_count": 7200,
                    "saturated_color": "0f0f0f",
                    "dominant_color": "0f0f0f",
                    "platforms": [],
                    "parent_platforms": [{"platform": {"id": 1, "name": "PC", "slug": "pc"}}],
                    "genres": [{"id": 4, "name": "Action", "slug": "action"}],
                    "stores": [],
                    "tags": [],
                    "esrb_rating": {"id": 4, "name": "Mature"},
                    "short_screenshots": [{"id": 1, "image": "https://example.com/gta-shot.jpg"}],
                },
                {
                    "id": 4200,
                    "slug": "portal-2",
                    "name": "Portal 2",
                    "released": "2011-04-18",
                    "tba": False,
                    "background_image": "https://example.com/portal.jpg",
                    "rating": 4.6,
                    "rating_top": 5,
                    "ratings": [],
                    "ratings_count": 5000,
                    "reviews_text_count": 70,
                    "added": 18000,
                    "added_by_status": {"owned": 9000},
                    "metacritic": 95,
                    "playtime": 11,
                    "suggestions_count": 200,
                    "updated": "2024-01-01T00:00:00Z",
                    "reviews_count": 5100,
                    "saturated_color": "101010",
                    "dominant_color": "101010",
                    "platforms": [],
                    "parent_platforms": [],
                    "genres": [],
                    "stores": [],
                    "tags": [],
                    "esrb_rating": {"id": 3, "name": "Teen"},
                    "short_screenshots": [],
                },
            ],
        }

        with patch("app.games_service.fetch_games", return_value=payload):
            refresh_response = self.client.post("/stellar/game-refresh")

        response = self.client.get("/stellar/games/search?q=grand&limit=5")

        self.assertEqual(refresh_response.status_code, 200)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            [
                {
                    "id": 3498,
                    "slug": "grand-theft-auto-v",
                    "name": "Grand Theft Auto V",
                    "background_image": "https://example.com/gta.jpg",
                    "released": "2013-09-17",
                    "metacritic": 92,
                    "rating": 4.47,
                    "genres": [{"id": 4, "name": "Action", "slug": "action"}],
                    "parent_platforms": [{"platform": {"id": 1, "name": "PC", "slug": "pc"}}],
                    "short_screenshots": [{"id": 1, "image": "https://example.com/gta-shot.jpg"}],
                }
            ],
        )

    def test_game_search_route_requires_two_characters(self):
        db_session.add(
            RawgGame(
                rawg_id=3498,
                slug="grand-theft-auto-v",
                name="Grand Theft Auto V",
                raw_json=json.dumps({"id": 3498, "name": "Grand Theft Auto V"}),
            )
        )
        db_session.commit()

        response = self.client.get("/stellar/games/search?q=g")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), [])

    def test_game_search_route_rejects_invalid_limit(self):
        response = self.client.get("/stellar/games/search?q=grand&limit=large")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json(), {"detail": "limit must be a number"})

    def test_game_details_route_fetches_and_caches_when_missing(self):
        payload = {
            "id": 12020,
            "slug": "left-4-dead-2",
            "name": "Left 4 Dead 2",
            "name_original": "Left 4 Dead 2",
            "description": "Co-op zombie shooter.",
        }

        with patch("app.games_service.fetch_game_detail", return_value=payload) as mock_fetch:
            response = self.client.get("/rawg/game_details/12020")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), payload)
        self.assertEqual(RawgGameDetail.query.count(), 1)
        self.assertEqual(RawgGameDetail.query.first().name, "Left 4 Dead 2")
        mock_fetch.assert_called_once_with(12020)

    def test_game_details_route_returns_cached_raw_json_without_querying_rawg(self):
        payload = {
            "id": 12020,
            "slug": "left-4-dead-2",
            "name": "Left 4 Dead 2",
            "name_original": "Left 4 Dead 2",
            "description": "Cached description.",
        }
        db_session.add(
            RawgGameDetail(
                id=12020,
                slug="left-4-dead-2",
                name="Left 4 Dead 2",
                name_original="Left 4 Dead 2",
                description="Cached description.",
                raw_json=json.dumps(payload),
            )
        )
        db_session.commit()

        with patch("app.games_service.fetch_game_detail") as mock_fetch:
            response = self.client.get("/rawg/game_details/12020")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), payload)
        mock_fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
