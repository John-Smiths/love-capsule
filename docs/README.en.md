# Love Time Capsule

[简体中文](../README.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [Español](README.es.md) · [Français](README.fr.md)

A self-hosted diary for couples. Write Markdown letters with photos, then decide how your partner can open each one. Once a letter is open, your partner can send a heart or leave a note.

## Get started

1. Install Python 3.11 or later and clone or download this repository.
2. Double-click `start.cmd` on Windows, or run `sh start.sh` on macOS or Linux.
3. Choose the installer language, IPv4 or IPv6 or both, access scope and port. The default port is 520. A fresh installation defaults to local access.
4. Set separate shared and author passwords, then open the address printed in the terminal. The default IPv4 address is <http://127.0.0.1:520>. Use the server’s LAN address if you enabled network access.

Choose immediate access, key only, automatic scheduled access, key **or** scheduled access, or scheduled time **and** key. The last mode accepts the key once the scheduled time has arrived.

## Manage an instance

Run these commands from an environment with the project dependencies installed. You can replace `python -m capsule` with `.\start.cmd` on Windows or `sh start.sh` on macOS/Linux.

```sh
python -m capsule manage setup
python -m capsule manage doctor
python -m capsule manage password reset admin
python -m capsule manage backup diary.capsule-backup
python -m capsule --data recovered manage restore diary.capsule-backup
python -m capsule manage upgrade
```

The web application and setup wizard offer fifteen languages. The reader and author studio save their themes separately. Back up your data directory and keys before upgrading. Use an HTTPS reverse proxy for public deployments. Backups contain content keys and should be stored privately.

[Deployment reference in Chinese](DEPLOYMENT.md) · [Translation guide in Chinese](TRANSLATIONS.md)

