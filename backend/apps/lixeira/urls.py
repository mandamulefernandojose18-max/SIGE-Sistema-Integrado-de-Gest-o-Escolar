from django.urls import path

from .views import LixeiraItemView, LixeiraListaView, LixeiraRestaurarView

urlpatterns = [
    path('', LixeiraListaView.as_view(), name='lixeira_lista'),
    path('<uuid:item_id>/restaurar/', LixeiraRestaurarView.as_view(), name='lixeira_restaurar'),
    path('<uuid:item_id>/', LixeiraItemView.as_view(), name='lixeira_item'),
]
