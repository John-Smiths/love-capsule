# Cápsula del amor

[简体中文](../README.md) · [繁體中文](README.zh-TW.md) · [English](README.en.md) · [日本語](README.ja.md) · [Français](README.fr.md)

Un diario privado para parejas que puedes alojar en tu propio equipo. Escribe cartas en Markdown, añade fotos y decide cómo podrá abrirlas tu pareja. Al abrir una carta, podrá enviar un corazón o dejar un mensaje.

## Primeros pasos

1. Instala Python 3.11 o posterior. Clona o descarga este repositorio.
2. En Windows, ejecuta `start.cmd`. En macOS o Linux, ejecuta `sh start.sh`.
3. Elige el idioma del asistente, el protocolo de red (IPv4, IPv6 o ambos), el ámbito de acceso y el puerto. El puerto predeterminado es 520 y una instalación nueva empieza con acceso local.
4. Crea una contraseña compartida y otra para el panel de escritura. Abre la dirección que aparece en la terminal. La dirección IPv4 inicial es <http://127.0.0.1:520>.

Una carta se puede abrir de inmediato, solo con clave, a la hora programada, con clave **o** a la hora programada, o a la hora programada **y** con clave. En este último modo, la clave se puede introducir al llegar la hora.

## Administrar la instalación

Instala primero las dependencias. Puedes sustituir `python -m capsule` por `.\start.cmd` en Windows o `sh start.sh` en macOS y Linux.

```sh
python -m capsule manage setup
python -m capsule manage doctor
python -m capsule manage password reset admin
python -m capsule manage backup diario.capsule-backup
python -m capsule --data recuperado manage restore diario.capsule-backup
python -m capsule manage upgrade
```

La web y el asistente ofrecen quince idiomas. Los temas de lectura y escritura se guardan por separado. Antes de actualizar, guarda el directorio de datos completo. Para un despliegue público, usa un proxy inverso HTTPS y protege las copias de seguridad, que contienen las claves.

[Guía de despliegue en chino](DEPLOYMENT.md) · [Guía de traducción en chino](TRANSLATIONS.md)

