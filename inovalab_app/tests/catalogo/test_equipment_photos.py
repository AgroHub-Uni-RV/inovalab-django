from io import BytesIO
from tempfile import TemporaryDirectory

from PIL import Image
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils.html import escape
from rest_framework.test import APIClient

from inovalab_app.catalogo.models import Equipamento
from inovalab_app.tests.conteudo.helpers import image_upload
from inovalab_app.tests.http import close_response


class EquipmentPhotoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_user('gestor_fotos')
        cls.admin.groups.add(Group.objects.get(name='Administradores'))
        cls.user = get_user_model().objects.create_user('leitor_fotos', is_staff=True)

    def test_equipment_list_uses_smaller_webp_and_detail_uses_larger_photo(self):
        self.client.force_login(self.user)
        response = self.client.get('/catalogo/equipamentos/')
        for machine in Equipamento.objects.filter(codigo_inicial__isnull=False):
            with self.subTest(machine=machine.nome):
                thumbnail_url = f'{machine.foto.url}&miniatura=1'
                self.assertContains(response, f'src="{escape(thumbnail_url)}"')
                self.assertNotContains(response, f'src="{machine.foto.url}"')
                detail = self.client.get(f'/catalogo/equipamentos/{machine.pk}/')
                self.assertContains(detail, f'src="{machine.foto.url}"')
                original = self.get_webp(machine.foto.url)
                thumbnail = self.get_webp(thumbnail_url)
                self.assertLess(len(thumbnail), len(original))
                with Image.open(BytesIO(thumbnail)) as image:
                    self.assertEqual(image.format, 'WEBP')
                    self.assertLessEqual(image.width, 240)
                    self.assertLessEqual(image.height, 180)

    def get_webp(self, url):
        response = self.client.get(url)
        try:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response['Content-Type'], 'image/webp')
            return b''.join(response.streaming_content)
        finally:
            close_response(response)

    def test_admin_can_upload_replace_and_clear_photo_but_normal_user_cannot(self):
        with TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            self.client.force_login(self.admin)
            response = self.client.post('/catalogo/equipamentos/novo/', {'nome': 'Máquina com foto',
                'descricao': 'Descrição', 'status': 'disponivel', 'foto': image_upload()})
            machine = Equipamento.objects.get(nome='Máquina com foto')
            self.assertRedirects(response, f'/catalogo/equipamentos/{machine.pk}/')
            self.assertTrue(machine.foto)
            self.assertContains(self.client.get(f'/catalogo/equipamentos/{machine.pk}/'), machine.foto.url)
            photo = self.client.get(machine.foto.url)
            self.assertEqual(photo.status_code, 200)
            self.assertTrue(b''.join(photo.streaming_content))
            close_response(photo)
            old_thumbnail_url = f'{machine.foto.url}&miniatura=1'
            old_thumbnail = self.get_webp(old_thumbnail_url)
            self.client.force_login(self.user)
            self.assertEqual(self.client.post(f'/catalogo/equipamentos/{machine.pk}/editar/',
                             {'foto': image_upload()}).status_code, 403)
            self.client.force_login(self.admin)
            url = f'/catalogo/equipamentos/{machine.pk}/editar/'
            self.client.post(url, {'nome': machine.nome, 'descricao': '', 'status': 'disponivel',
                                   'foto': image_upload(size=(900, 600), color='green')})
            machine.refresh_from_db()
            thumbnail_url = f'{machine.foto.url}&miniatura=1'
            self.assertEqual(self.client.get(old_thumbnail_url).status_code, 404)
            self.assertNotEqual(self.get_webp(thumbnail_url), old_thumbnail)
            self.client.post(url, {'nome': machine.nome, 'descricao': '', 'status': 'disponivel', 'foto-clear': 'on'})
            machine.refresh_from_db()
            self.assertFalse(machine.foto)
            self.assertFalse(machine.foto_miniatura_webp)
            self.assertEqual(self.client.get(thumbnail_url).status_code, 404)

    def test_invalid_image_is_rejected_and_unpictured_equipment_has_placeholder(self):
        self.client.force_login(self.admin)
        invalid = SimpleUploadedFile('foto.png', b'not an image', content_type='image/png')
        response = self.client.post('/catalogo/equipamentos/novo/', {'nome': 'Inválido', 'descricao': '',
                                   'status': 'disponivel', 'foto': invalid})
        self.assertEqual(response.status_code, 200)
        self.assertIn('foto', response.context['form'].errors)
        self.assertFalse(Equipamento.objects.filter(nome='Inválido').exists())
        machine = Equipamento.objects.create(nome='Máquina sem foto')
        response = self.client.get(f'/catalogo/equipamentos/{machine.pk}/')
        self.assertContains(response, machine.nome)

    def test_photo_endpoint_requires_login_and_cannot_serve_unrelated_files(self):
        machine = Equipamento.objects.filter(codigo_inicial='impressora-3d').get()
        self.assertTrue(machine.foto)
        self.assertEqual(self.client.get(machine.foto.url).status_code, 302)
        self.assertEqual(self.client.get(f'{machine.foto.url}&miniatura=1').status_code, 302)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get('/catalogo/equipamentos/foto/', {'arquivo': 'perfis/privado.webp'}).status_code, 404)
        self.assertEqual(self.client.get('/catalogo/equipamentos/foto/', {'arquivo': '../db.sqlite3'}).status_code, 404)
        self.assertEqual(self.client.get('/catalogo/equipamentos/foto/').status_code, 404)

    def test_equipment_api_supports_photo_upload_and_read(self):
        with TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            client = APIClient()
            client.force_login(self.admin)
            response = client.post('/api/v1/equipamentos/', {'nome': 'Máquina API', 'descricao': '',
                'status': 'disponivel', 'foto': image_upload()}, format='multipart')
            self.assertEqual(response.status_code, 201)
            self.assertTrue(response.data['foto'])

    def test_equipment_booking_is_retired_and_photo_remains_in_catalog(self):
        self.client.force_login(self.user)
        machine = Equipamento.objects.get(codigo_inicial='impressora-3d')
        self.assertEqual(self.client.get('/agenda/novo/?categoria=equipamento').status_code, 400)
        response = self.client.post('/agenda/novo/', {'categoria': 'equipamento', 'objeto': machine.pk})
        self.assertTrue(response.context['form'].errors)
        self.assertContains(self.client.get(f'/catalogo/equipamentos/{machine.pk}/'), machine.foto.url)
