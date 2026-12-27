# Публикация на сервере

Чат открывается по адресу `http://89.169.2.71:18473`.

Само приложение слушает только `127.0.0.1:18471`. Снаружи его показывает nginx на порту `18473` и только на адресе `89.169.2.71`.

Код лежит в `/opt/movarex`.

## 1. Поставить код

На сервере:

```bash
sudo mkdir -p /opt/movarex
sudo chown "$USER":"$USER" /opt/movarex
git clone <адрес-репозитория> /opt/movarex
cd /opt/movarex
```

Если папка уже создана и в неё нужно забрать обновление:

```bash
cd /opt/movarex
git pull
```

## 2. Окружение и ключ

Нужны Python 3.11 или новее.

```bash
cd /opt/movarex
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

В `/opt/movarex/.env` вставьте ключ VseGPT:

```env
VSEGPT_API_KEY=ваш_ключ
VSEGPT_BASE_URL=https://api.vsegpt.ru/v1
VSEGPT_MODEL=deepseek/deepseek-chat
```

Порты в `.env` на запуск не влияют. Их задают файлы systemd и nginx.

## 3. Пользователь сервиса

```bash
sudo useradd --system --home /opt/movarex --shell /usr/sbin/nologin movarex
sudo chown -R movarex:movarex /opt/movarex
sudo chmod 600 /opt/movarex/.env
```

## 4. systemd

```bash
sudo cp /opt/movarex/deploy/movarex-chat.service /etc/systemd/system/movarex-chat.service
sudo systemctl daemon-reload
sudo systemctl enable --now movarex-chat
sudo systemctl status movarex-chat
```

Проверка, что приложение отвечает локально:

```bash
curl -s http://127.0.0.1:18471/api/health
```

В ответе должно быть `"ok": true` и `"has_api_key": true`.

## 5. nginx

Нужен уже установленный nginx. Конфиг слушает только `89.169.2.71:18473`.

```bash
sudo cp /opt/movarex/deploy/movarex-chat.nginx /etc/nginx/sites-available/movarex-chat
sudo ln -s /etc/nginx/sites-available/movarex-chat /etc/nginx/sites-enabled/movarex-chat
sudo nginx -t
sudo systemctl reload nginx
```

Если на сервере нет каталога `sites-enabled`, положите файл в `/etc/nginx/conf.d/movarex-chat.conf` и снова выполните `nginx -t` и `reload`.

Если включён firewall, откройте внешний порт:

```bash
sudo ufw allow 18473/tcp
```

## 6. Открыть чат

В браузере: `http://89.169.2.71:18473`

## Обновление

```bash
cd /opt/movarex
git pull
.venv/bin/pip install -r requirements.txt
sudo systemctl restart movarex-chat
```

База знаний читается при старте сервиса. После правки файлов в `knowledge/longevity-combo/` нужен `sudo systemctl restart movarex-chat`.

Логи приложения:

```bash
sudo journalctl -u movarex-chat -f
```
