from django.urls import path

from .views_material import MaterialDescarregarView, MaterialPortaisView

urlpatterns = [
    path('', MaterialPortaisView.as_view(), name='material_portais'),
    path('descarregar/', MaterialDescarregarView.as_view(), name='material_portais_descarregar'),
]
