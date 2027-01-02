#!/bin/bash
set -e

# ===== 配置 =====
PIP_INDEX_URL="https://pypi.tuna.tsinghua.edu.cn/simple"
PIP_TRUSTED_HOST="pypi.tuna.tsinghua.edu.cn"
NPM_REGISTRY="https://registry.npmmirror.com"
APP_DIR="/app"
PORT="${PORT:-8000}"

echo "========================================"
echo "  MiniPic 容器启动脚本"
echo "========================================"

# ===== 1. 安装后端依赖 =====
echo "[1/3] 安装 Python 依赖（清华源）..."
pip install --no-cache-dir \
    -i "$PIP_INDEX_URL" \
    --trusted-host "$PIP_TRUSTED_HOST" \
    -r requirements.txt

# ===== 2. 构建前端 =====
echo "[2/3] 构建前端..."
cd "$APP_DIR/front"

# 设置 npm 国内源
npm config set registry "$NPM_REGISTRY"

npm install --no-audit --no-fund
npm run build

cd "$APP_DIR"

# ===== 3. 启动服务 =====
echo "[3/3] 启动服务 (端口 $PORT)..."
echo "========================================"

exec python -m app.main
