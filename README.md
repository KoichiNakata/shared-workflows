# shared-workflows

`KoichiNakata` 配下の複数リポジトリで共通利用する GitHub Actions Reusable Workflows を一元管理するリポジトリです。

## 提供する Reusable Workflows

| ワークフロー | 用途 | 主な入力 | 必須シークレット |
| --- | --- | --- | --- |
| `.github/workflows/claude-code-review.yml` | PR 作成・更新時の自動 Claude コードレビュー（共通基準 + リポジトリ固有上乗せ） | `max_turns` (default `30`), `timeout_minutes` (default `15`), `claude_md_path`, `extra_guidelines_path`, `extra_instructions` | `CLAUDE_CODE_OAUTH_TOKEN` |
| `.github/workflows/claude-assistant.yml` | Issue / PR での `@claude` メンション対話アシスタント | `max_turns` (default `15`), `timeout_minutes` (default `20`), `fetch_depth` (default `0`) | `CLAUDE_CODE_OAUTH_TOKEN` |

## 初期セットアップ（GitHub 側の設定）

1. GitHub 上で `KoichiNakata/shared-workflows` リポジトリを作成する（Public / Private どちらでも動作）。
2. **Private リポジトリにする場合のみ**、GitHub の以下設定を有効化する。
   - `Settings` -> `Actions` -> `General` -> `Access`
   - **Accessible from repositories owned by 'KoichiNakata' user** を選択して Save
   - 共通レビュー基準はワークフロー内に埋め込んでランナーの `${RUNNER_TEMP}` へ出力するため、追加の PAT 設定は不要です。
3. 本リポジトリをプッシュし、`v1` タグを作成する。

```bash
git remote add origin git@github.com:KoichiNakata/shared-workflows.git
git push -u origin main
git tag -f v1
git push -f origin v1
```

## 呼び出し側リポジトリでの使い方

呼び出し側リポジトリにシークレット `CLAUDE_CODE_OAUTH_TOKEN` を登録し、以下の薄いラッパーを配置します。

### 1. 自動 PR コードレビュー (`.github/workflows/claude-code-review.yml`)

```yaml
name: Claude Code Review

on:
  pull_request:
    types: [opened, synchronize, ready_for_review]

permissions:
  contents: read
  pull-requests: write
  issues: write
  id-token: write

concurrency:
  group: claude-review-${{ github.event.pull_request.number }}
  cancel-in-progress: true

jobs:
  claude-review:
    if: github.event.pull_request.draft == false
    uses: KoichiNakata/shared-workflows/.github/workflows/claude-code-review.yml@v1
    with:
      max_turns: 30
    secrets:
      CLAUDE_CODE_OAUTH_TOKEN: ${{ secrets.CLAUDE_CODE_OAUTH_TOKEN }}
```

- 呼び出し側リポジトリに `CLAUDE.md` や `.github/claude-review-guidelines.md` があれば自動で読み込み、共通基準に上乗せしてレビューします。
- 存在しないファイルは自動スキップされるため、新規リポジトリはラッパー配置だけで動きます。

### 2. `@claude` メンションアシスタント (`.github/workflows/claude.yml`)

```yaml
name: Claude Code Assistant

on:
  issue_comment:
    types: [created]
  pull_request_review_comment:
    types: [created]
  pull_request_review:
    types: [submitted]
  issues:
    types: [opened, assigned]

permissions:
  contents: read
  pull-requests: write
  issues: write
  id-token: write
  actions: read

jobs:
  claude-interactive:
    if: |
      (github.event_name == 'issue_comment' && contains(github.event.comment.body, '@claude')) ||
      (github.event_name == 'pull_request_review_comment' && contains(github.event.comment.body, '@claude')) ||
      (github.event_name == 'pull_request_review' && contains(github.event.review.body, '@claude')) ||
      (github.event_name == 'issues' && (contains(github.event.issue.body, '@claude') || contains(github.event.issue.title, '@claude')))
    uses: KoichiNakata/shared-workflows/.github/workflows/claude-assistant.yml@v1
    with:
      max_turns: 15
    secrets:
      CLAUDE_CODE_OAUTH_TOKEN: ${{ secrets.CLAUDE_CODE_OAUTH_TOKEN }}
```

## ローカル検証

```bash
python3 scripts/validate_workflows.py ../portfolio-workbench
```
