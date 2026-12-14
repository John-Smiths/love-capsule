# Capsule du temps à deux

[简体中文](../README.md) · [繁體中文](README.zh-TW.md) · [English](README.en.md) · [日本語](README.ja.md) · [Español](README.es.md)

Un journal privé à héberger soi-même. Écrivez des lettres en Markdown, ajoutez des photos et choisissez les conditions d’ouverture. Après avoir ouvert une lettre, votre partenaire peut envoyer un cœur ou laisser un message.

## Démarrage

1. Installez Python 3.11 ou une version ultérieure, puis clonez ou téléchargez ce dépôt.
2. Sous Windows, lancez `start.cmd`. Sous macOS ou Linux, lancez `sh start.sh`.
3. Choisissez la langue, IPv4 ou IPv6 ou les deux, le périmètre d’accès et le port. Le port par défaut est 520. Une nouvelle installation est accessible localement par défaut.
4. Définissez un mot de passe partagé et un mot de passe d’écriture distinct. Ouvrez l’adresse affichée dans le terminal. L’adresse IPv4 par défaut est <http://127.0.0.1:520>.

Une lettre peut s’ouvrir immédiatement, avec sa clé, à la date prévue, avec sa clé **ou** à la date prévue, ou à la date prévue **et** avec sa clé. Dans ce dernier mode, la clé ne peut être saisie qu’une fois la date atteinte.

## Gérer une installation

Installez d’abord les dépendances. Vous pouvez remplacer `python -m capsule` par `.\start.cmd` sous Windows ou par `sh start.sh` sous macOS et Linux.

```sh
python -m capsule manage setup
python -m capsule manage doctor
python -m capsule manage password reset admin
python -m capsule manage backup journal.capsule-backup
python -m capsule --data restaure manage restore journal.capsule-backup
python -m capsule manage upgrade
```

Le site et l’assistant proposent quinze langues. Les thèmes de lecture et d’écriture se règlent séparément. Sauvegardez le dossier des données avant une mise à jour. Pour un déploiement public, utilisez un proxy inverse HTTPS et protégez les sauvegardes, car elles contiennent les clés.

[Guide de déploiement en chinois](DEPLOYMENT.md) · [Guide de traduction en chinois](TRANSLATIONS.md)

