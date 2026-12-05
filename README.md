## To see the engine logs:

`tail -f "/Users/vpankrat/Personal/Chess engine/engine.log"`

## When new version is ready
# 1. Commit
git add -A
git commit -m "Alpha-beta search"

# 2. Set version tag
git tag v2

# 3. Upload tag to a separate folder and set a depencecy there
git worktree add --detach "../Chess engines/versions/v2" v2
cd "../Chess engines/versions/v2" && uv sync