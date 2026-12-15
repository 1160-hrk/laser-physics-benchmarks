# Source from the launcher with tools_root and adapter_tmp set.
# The caller owns a fresh private temporary directory and its cleanup.
unset VIRTUAL_ENV UV_PROJECT_ENVIRONMENT UV_PYTHON PYTHONPATH PYTHONHOME
unset GIT_EXEC_PATH GIT_TEMPLATE_DIR GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE
export PATH="$tools_root/git/bin:$tools_root/uv:/usr/bin:/bin:/usr/sbin:/sbin"
export GIT_CONFIG_NOSYSTEM=1
export GIT_CONFIG_GLOBAL=/dev/null
echo "Preparing isolated Git adapter..."
"$tools_root/uv/uv" --no-config venv --managed-python --python 3.12 "$adapter_tmp/env" || return 1
export LASERBENCH_GIT_PYTHON="$adapter_tmp/env/bin/python"
"$tools_root/uv/uv" --no-config --offline pip install --python "$LASERBENCH_GIT_PYTHON" \
    --no-index --find-links "$tools_root/git/wheels" --require-hashes --only-binary :all: \
    -r "$tools_root/git/requirements.txt" || return 1
"$tools_root/uv/uv" --no-config pip check --python "$LASERBENCH_GIT_PYTHON" || return 1
"$tools_root/git/bin/git" --version || return 1
