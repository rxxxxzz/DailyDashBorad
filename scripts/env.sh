#!/usr/bin/env bash
# 在当前 shell 中启用工作区内置的便携版 Node/npm
# 用法: source scripts/env.sh   （支持 bash / zsh）

if [ -n "${BASH_SOURCE:-}" ]; then
  _ENV_FILE="${BASH_SOURCE[0]}"
else
  # zsh 等 shell 下 source 时 $0 为脚本路径
  _ENV_FILE="$0"
fi

ROOT_DIR="$(cd "$(dirname "$_ENV_FILE")/.." && pwd)"
unset _ENV_FILE

if [ ! -x "$ROOT_DIR/.tools/node/bin/node" ]; then
  echo "未找到本地 Node 环境，请先运行: bash scripts/setup-env.sh" >&2
  return 1 2>/dev/null || exit 1
fi

export PATH="$ROOT_DIR/.tools/node/bin:$PATH"
export npm_config_cache="$ROOT_DIR/.tools/npm-cache"
export npm_config_update_notifier=false
export npm_config_fund=false
export npm_config_audit=false
