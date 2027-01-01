# Публикация на сервере

Консультант открывается по адресу `http://89.169.2.71:18473`.
Чат правок открывается по адресу `http://89.169.2.71:18474`.

Консультант слушает `127.0.0.1:18471`. Чат правок слушает `127.0.0.1:18472`.
Снаружи их показывает nginx только на адресе `89.169.2.71`.

Код лежит в `/opt/movarex`. Оба сервиса запускаются от пользователя `movarex`.

## 1. Поставить код

На сервере под root:

```bash
mkdir -p /opt/movarex
git clone <адрес-репозитория> /opt/movarex
cd /opt/movarex
```

Если папка уже создана и в неё нужно забрать обновление:

```bash
cd /opt/movarex
git pull
```

Для чата правок `/opt/movarex` должен быть git-клоном, и `git push` в GitHub должен проходить с этого сервера.

Сервисы работают от пользователя `movarex`. Если `git clone`, `git pull`, `git reset` или другую команду git выполняли от root, сразу верните владельца:

```bash
chown -R movarex:movarex /opt/movarex
chmod 600 /opt/movarex/.env
```

Иначе чат правок падает с ошибкой `insufficient permission for adding an object to repository database .git/objects`.

## 2. Окружение и ключи

Нужны Python 3.11 или новее.

```bash
cd /opt/movarex
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
chmod 600 /opt/movarex/.env
```

В `/opt/movarex/.env` заполните:

```env
VSEGPT_API_KEY=ваш_ключ_vsegpt
VSEGPT_BASE_URL=https://api.vsegpt.ru/v1
VSEGPT_MODEL=deepseek/deepseek-chat

MANAGE_PASSWORD=пароль_чата_правок
OPENROUTER_API_KEY=ваш_ключ_openrouter
CODER_MODEL=openrouter:anthropic/claude-sonnet-4.5

HTTPS_PROXY=http://LOGIN:PASSWORD@host:port
HTTP_PROXY=http://LOGIN:PASSWORD@host:port

CHAT_HEALTH_URL=http://127.0.0.1:18471/api/health
CHAT_RESTART_COMMAND=sudo /bin/systemctl restart movarex-chat
MANAGE_HEALTH_URL=http://127.0.0.1:18472/api/health
MANAGE_RESTART_COMMAND=sudo /bin/systemctl restart movarex-manage
GIT_PUSH=1
```

Пользователю `movarex` нужно право без пароля перезапускать оба сервиса:

```bash
movarex ALL=(root) NOPASSWD: /bin/systemctl restart movarex-chat, /bin/systemctl restart movarex-manage
```

Если прокси задаётся отдельными полями, вместо `HTTPS_PROXY` и `HTTP_PROXY` укажите `PROXY_HOST`, `PROXY_PORT`, `PROXY_USER` и `PROXY_PASSWORD`.

## 3. systemd

Сначала создайте отдельный домашний каталог сервисов, чтобы `.bash_history`, `.cache` и похожие файлы не появлялись в `/opt/movarex`:

```bash
mkdir -p /var/lib/movarex
chown movarex:movarex /var/lib/movarex
cp /opt/movarex/deploy/movarex-chat.service /etc/systemd/system/movarex-chat.service
cp /opt/movarex/deploy/movarex-manage.service /etc/systemd/system/movarex-manage.service
systemctl daemon-reload
systemctl enable --now movarex-chat
systemctl enable --now movarex-manage
systemctl status movarex-chat
systemctl status movarex-manage
```

Если сервисы уже работают, после копирования новых unit-файлов выполните `systemctl daemon-reload` и перезапустите оба сервиса.

Проверка:

```bash
curl -s http://127.0.0.1:18471/api/health
curl -s http://127.0.0.1:18472/api/health
```

У консультанта должно быть `"ok": true` и `"has_api_key": true`.
У чата правок должно быть `"ok": true`, `"has_password": true` и `"has_openrouter_key": true`.

## 4. Фаервол и nginx

```bash
ufw allow 18473/tcp
ufw allow 18474/tcp
ufw status
cp /opt/movarex/deploy/movarex-chat.nginx /etc/nginx/sites-available/movarex-chat
cp /opt/movarex/deploy/movarex-manage.nginx /etc/nginx/sites-available/movarex-manage
ln -s /etc/nginx/sites-available/movarex-chat /etc/nginx/sites-enabled/movarex-chat
ln -s /etc/nginx/sites-available/movarex-manage /etc/nginx/sites-enabled/movarex-manage
nginx -t
systemctl reload nginx
```

Если ссылка уже существует, повторный `ln` не нужен.

Если на сервере нет каталога `sites-enabled`, положите файлы в `/etc/nginx/conf.d/` и снова выполните `nginx -t` и `systemctl reload nginx`.

## 5. Открыть

- консультант: `http://89.169.2.71:18473`
- чат правок: `http://89.169.2.71:18474`

## Обновление

```bash
cd /opt/movarex
git pull
chown -R movarex:movarex /opt/movarex
chmod 600 /opt/movarex/.env
.venv/bin/pip install -r requirements.txt
systemctl restart movarex-chat
systemctl restart movarex-manage
```

Логи:

```bash
journalctl -u movarex-chat -f
journalctl -u movarex-manage -f
```
