# Руководство по деплою проекта на сервер (PostgreSQL + Django + Gunicorn + Nginx + Redis + Celery)

Данный документ описывает пошаговую инструкцию по установке, настройке и запуску Django-проекта в продакшн-окружении на Linux-сервере (Ubuntu).  

---

## 1. Установка и настройка базы данных PostgreSQL

### Установка PostgreSQL
```bash
sudo apt install postgresql postgresql-contrib
```

### Вход в консоль PostgreSQL
```bash
sudo -u postgres psql
```

### Создание базы данных и пользователя
```sql
CREATE DATABASE db_name;
CREATE ROLE db_username WITH PASSWORD 'db_password';
ALTER ROLE db_username WITH LOGIN;
GRANT ALL PRIVILEGES ON DATABASE db_name TO db_username;
ALTER USER db_username CREATEDB;
```

---

## 2. Создание виртуального окружения

### Создание директории проекта
```bash
mkdir /home/myusername/myprojectdir
cd /home/myusername/myprojectdir
```

### Установка Python-виртуального окружения
```bash
sudo apt install python3-venv
```

### Создание и активация окружения
```bash
python3 -m venv venv
source venv/bin/activate
```

---

## 3. Перенос проекта и выполнение миграций

### Загрузка проекта
Перенесите файлы проекта на сервер (например, через **FileZilla** или `scp`).

### Установка зависимостей
```bash
pip install -r requirements.txt
```

### Применение миграций
```bash
python3 manage.py migrate
```

---

## 4. Сбор статики и запуск проекта

### Сбор статики
```bash
python3 manage.py collectstatic
```

---

## 5. Настройка Gunicorn

### Создание сокета Gunicorn
```bash
sudo nano /etc/systemd/system/gunicorn.socket
```

**Содержимое файла:**
```ini
[Unit]
Description=gunicorn socket

[Socket]
ListenStream=/run/gunicorn.sock

[Install]
WantedBy=sockets.target
```

---

### Создание службы Gunicorn
```bash
sudo nano /etc/systemd/system/gunicorn.service
```

**Содержимое файла:**
```ini
[Unit]
Description=gunicorn daemon
Requires=gunicorn.socket
After=network.target

[Service]
User=myusername
Group=www-data
WorkingDirectory=/home/myusername/myprojectdir
ExecStart=/home/myusername/myprojectdir/venv/bin/gunicorn \
          --access-logfile - \
          --workers 3 \
          --bind unix:/run/gunicorn.sock \
          myproject.wsgi:application

[Install]
WantedBy=multi-user.target
```

### Запуск и активация Gunicorn
```bash
sudo systemctl start gunicorn.socket
sudo systemctl enable gunicorn.socket
```

### Проверка статуса
```bash
sudo systemctl status gunicorn.socket
```

---

## 6. Установка и настройка Nginx

### Установка Nginx
```bash
sudo apt install nginx
```

### Создание конфигурации сайта
```bash
sudo nano /etc/nginx/sites-available/myproject
```

**Содержимое файла:**
```nginx
server {
    listen 80;
    server_name server_domain_or_IP;

    location = /favicon.ico { access_log off; log_not_found off; }

    location /static/ {
        root /home/myusername/myprojectdir;
    }

    location / {
        include proxy_params;
        proxy_pass http://unix:/run/gunicorn.sock;
    }
}
```

### Активация конфигурации
```bash
sudo ln -s /etc/nginx/sites-available/myproject /etc/nginx/sites-enabled
```

### Проверка корректности конфигурации
```bash
sudo nginx -t
```

### Перезапуск Nginx
```bash
sudo systemctl restart nginx
```

---

## 7. Установка и настройка Redis

### Установка Redis
```bash
sudo apt install redis-server
```

### Настройка Redis
```bash
sudo nano /etc/redis/redis.conf
```

**Измените параметр:**
```
supervised systemd
```

### Перезапуск Redis
```bash
sudo systemctl restart redis.service
```

---

## 8. Установка и настройка Celery

### Создание службы Celery
```bash
sudo nano /etc/systemd/system/celery.service
```

**Содержимое файла:**
```ini
[Unit]
Description=Celery Service
After=network.target

[Service]
User=myusername
Group=www-data
WorkingDirectory=/home/myusername/myprojectdir
EnvironmentFile=/home/myusername/myprojectdir/.env
ExecStart=/home/myusername/myprojectdir/venv/bin/celery -A myproject worker -l INFO

[Install]
WantedBy=multi-user.target
```

### Запуск и включение Celery
```bash
sudo systemctl start celery
sudo systemctl enable celery
```

---

## ✅ Проверка и отладка

### Проверка статуса сервисов
```bash
sudo systemctl status gunicorn
sudo systemctl status nginx
sudo systemctl status redis
sudo systemctl status celery
```

### Перезапуск сервисов при изменениях
```bash
sudo systemctl daemon-reload
sudo systemctl restart gunicorn
sudo systemctl restart nginx
sudo systemctl restart redis
sudo systemctl restart celery
```
