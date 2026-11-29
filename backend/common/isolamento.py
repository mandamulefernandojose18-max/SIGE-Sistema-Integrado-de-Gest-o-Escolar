"""Protecção dos serializers institucionais: a escola de um registo não muda, não se ligam registos de outra
escola e os campos de aprovação só são escritos pelas acções de aprovar/validar/homologar."""
from django.db import models
from rest_framework import serializers


class IsolamentoEscolaMixin:
    """Usar antes de ModelSerializer. `campos_de_aprovacao` são ignorados quando vêm do cliente."""
    campos_de_aprovacao = ()

    def run_validation(self, *args, **kwargs):
        attrs = super().run_validation(*args, **kwargs)
        for campo in self.campos_de_aprovacao:
            attrs.pop(campo, None)
        return self._isolar(attrs)

    def _isolar(self, attrs):
        instancia = self.instance if isinstance(self.instance, models.Model) else None
        escola_id = getattr(instancia, 'escola_id', None)
        request = self.context.get('request')
        if instancia is None and request is not None:
            from common.utils.tenant import get_tenant_escola
            escola_id = getattr(get_tenant_escola(request), 'pk', None)
        if 'escola' in attrs:
            nova = getattr(attrs['escola'], 'pk', None)
            if instancia is not None and nova != instancia.escola_id:
                raise serializers.ValidationError({'escola': 'A escola de um registo não pode ser alterada.'})
            if escola_id and nova and nova != escola_id:
                raise serializers.ValidationError({'escola': 'Só pode registar dados na sua própria escola.'})
        if not escola_id:
            return attrs
        for campo, valor in attrs.items():
            if campo == 'escola':
                continue
            for objecto in (valor if isinstance(valor, (list, tuple)) else [valor]):
                if isinstance(objecto, models.Model) and getattr(objecto, 'escola_id', None) not in (None, escola_id):
                    raise serializers.ValidationError({campo: 'O registo escolhido pertence a outra escola.'})
        return attrs
