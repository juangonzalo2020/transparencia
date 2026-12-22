
from django.urls import path
from django.contrib.auth.views import LogoutView

from .views import (
    LoginInstitucionalView,
    cambiar_password,
)


app_name = 'usuarios'


urlpatterns = [

    path(
        'login/',
        LoginInstitucionalView.as_view(),
        name='login'
    ),

    path(
        'logout/',
        LogoutView.as_view(),
        name='logout'
    ),

    path(
        'cambiar-password/',
        cambiar_password,
        name='cambiar_password'
    ),

]
