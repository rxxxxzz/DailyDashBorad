#!/usr/bin/env bash
# 安装本地验证环境：下载便携版 Node.js 并安装前端依赖
# 不会修改系统全局环境，所有文件都在项目的 .tools/ 目录下
set -euo pipefail

NODE_VERSION="20.18.1"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOOLS_DIR="$ROOT_DIR/.tools"
NODE_DIR="$TOOLS_DIR/node"

case "$(uname -s)" in
  Darwin) OS="darwin" ;;
  Linux) OS="linux" ;;
  *) echo "不支持的系统: $(uname -s)" >&2; exit 1 ;;
esac

case "$(uname -m)" in
  arm64|aarch64) ARCH="arm64" ;;
  x86_64|amd64) ARCH="x64" ;;
  *) echo "不支持的架构: $(uname -m)" >&2; exit 1 ;;
esac

if [ ! -x "$NODE_DIR/bin/node" ]; then
  echo "下载便携版 Node.js v$NODE_VERSION ($OS-$ARCH)..."
  mkdir -p "$TOOLS_DIR"
  TARBALL="$TOOLS_DIR/node.tar.gz"
  URL="https://nodejs.org/dist/v$NODE_VERSION/node-v$NODE_VERSION-$OS-$ARCH.tar.gz"
  curl -fL --retry 3 --retry-delay 2 "$URL" -o "$TARBALL"
  rm -rf "$NODE_DIR"
  tar -xzf "$TARBALL" -C "$TOOLS_DIR"
  mv "$TOOLS_DIR/node-v$NODE_VERSION-$OS-$ARCH" "$NODE_DIR"
  rm -f "$TARBALL"
fi

# shellcheck source=/dev/null
source "$ROOT_DIR/scripts/env.sh"
node -v
npm -v

echo "安装前端依赖..."
cd "$ROOT_DIR/frontend"
npm install

echo
echo "验证环境已就绪。后续用法:"
echo "  source scripts/env.sh"
echo "  cd frontend && npm run dev    # 本地预览"
echo "  cd frontend && npm run build  # 生产构建"
