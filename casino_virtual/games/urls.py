from django.urls import path

from . import views


app_name = "games"

urlpatterns = [
    path("", views.game_lobby, name="home"),
    path("history/", views.game_history, name="history"),
    path("operations/", views.game_operations, name="operations"),
    path("result/<uuid:session_id>/", views.game_result, name="result"),
    path("<slug:game_code>/", views.play_game_view, name="play"),
]
