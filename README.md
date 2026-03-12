# 网页截图 API（可商用）

这是一个可直接部署的「网页截图 API」基础版，带有：

- API Key 鉴权（按客户发 key）
- Chromium 截图（支持 full_page 与 viewport）
- 调用日志入库（SQLite）
- 使用量查询接口（可用于计费）

> 你可以按 `total_requests * 单价` 的方式向客户收费（例如每次 $0.01）。

---

## 1) 本地安装

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

## 2) 配置环境变量

```bash
cp .env.example .env
export $(cat .env | xargs)
```

可用变量：

- `API_KEYS`：逗号分隔，允许调用截图接口的 key 列表
- `ADMIN_TOKEN`：查询 usage 的管理 token
- `USAGE_DB_PATH`：SQLite 路径，默认 `usage.db`

## 3) 启动服务

```bash
uvicorn app:app --host 0.0.0.0 --port 8000
```

## 4) 调用截图接口

```bash
curl -X POST 'http://127.0.0.1:8000/v1/screenshot' \
  -H 'Content-Type: application/json' \
  -H 'x-api-key: demo-key' \
  -d '{
    "url": "https://example.com",
    "full_page": true,
    "viewport_width": 1280,
    "viewport_height": 720,
    "wait_until": "networkidle"
  }'
```

返回 `image_base64`（PNG）。你可以直接转存对象存储并生成下载链接给客户。

## 5) 查询客户用量（用于计费）

```bash
curl 'http://127.0.0.1:8000/v1/usage/demo-key' \
  -H 'admin-token: admin-demo-token'
```

示例响应：

```json
{
  "api_key": "demo-key",
  "total_requests": 23,
  "price_hint": "$0.23"
}
```

---

## 6) 你有 VPS 时，推荐这样部署（Ubuntu 示例）

### 6.1 安装系统依赖

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip nginx
```

### 6.2 拉代码并安装 Python 依赖

```bash
git clone <你的仓库地址> /opt/screenshot-api
cd /opt/screenshot-api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

> 如果 `playwright install chromium` 报缺少系统库，执行：

```bash
sudo /opt/screenshot-api/.venv/bin/python -m playwright install-deps chromium
```

### 6.3 配置环境变量文件

```bash
cp .env.example .env
nano .env
```

建议最少改这两个值：

- `API_KEYS=你给客户分配的key1,你给客户分配的key2`
- `ADMIN_TOKEN=换成复杂随机字符串`

### 6.4 用 systemd 托管（开机自启）

创建 `/etc/systemd/system/screenshot-api.service`：

```ini
[Unit]
Description=Screenshot API
After=network.target

[Service]
User=root
WorkingDirectory=/opt/screenshot-api
EnvironmentFile=/opt/screenshot-api/.env
ExecStart=/opt/screenshot-api/.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

启动服务：

```bash
sudo systemctl daemon-reload
sudo systemctl enable screenshot-api
sudo systemctl start screenshot-api
sudo systemctl status screenshot-api
```

### 6.5 用 Nginx 暴露域名

创建 `/etc/nginx/sites-available/screenshot-api`：

```nginx
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

启用配置：

```bash
sudo ln -s /etc/nginx/sites-available/screenshot-api /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

### 6.6（可选）开启 HTTPS

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d your-domain.com
```

拿到证书后，你就可以对外卖 API 了。

---

## 商业化建议

- **按次计费**：每 1000 次请求一个套餐价
- **包月 + 超额**：包 10 万次/月，超出按次收费
- **分辨率分级**：基础分辨率便宜，高清/整页更贵
- **SLA 分级**：普通队列与优先队列不同价格

如果你要上线赚钱，下一步建议加上：

1. Redis + 队列（异步截图，提高吞吐）
2. Stripe/支付宝订单系统
3. 每个 key 的限流（防刷）
4. 对象存储（S3/OSS）而不是直接返回 base64
5. 失败重试和告警
