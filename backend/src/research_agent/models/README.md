# Research Workspace データモデル設計

## 概要

Research Workspace は、検索・論文調査・レポート生成・出典管理を継続的に蓄積するための永続化基盤を提供する。

設計方針として、論文中心ではなく「情報源（SourceDocument）中心」のモデルを採用する。

これにより OpenAlex、PubMed、arXiv、Web検索、PDF、Markdown、GitHub など異なるソースを同一の構造で管理できる。

---

# ER概要

```text
Project
 ├─ ResearchSession
 │
 ├─ SourceDocument
 │
 ├─ Citation
 │
 └─ ResearchArtifact
```

---

# projects

## 目的

Research Workspace の最上位エンティティ。

調査対象ごとに作成される。

例

```text
MPC制御と強化学習調査

GraphRAG研究

Integra Resources投資分析

Research Agent Hub開発
```

## 役割

- 調査対象の管理
- 履歴の集約
- 出典の管理単位
- ファイル管理単位
- 将来の権限制御単位

## 主な保持情報

```text
ID
名称
説明
種別
状態
作成日時
更新日時
論理削除日時
```

---

# research_sessions

## 目的

単一の調査実行を表現する。

Projectが調査対象を表すのに対し、ResearchSessionは個々の調査活動を表す。

例

```text
OpenAlex検索

MPCとRLの比較分析

PubMed調査

GraphRAG最新動向調査
```

## 役割

- 調査履歴管理
- 検索履歴管理
- 出典追跡
- レポート生成履歴管理

## 主な保持情報

```text
ID
ProjectID
調査クエリ
要約
作成日時
更新日時
論理削除日時
```

---

# source_documents

## 目的

Research Workspaceの知識基盤。

あらゆる外部情報を統一フォーマットで管理する。

## 管理対象

```text
OpenAlex論文

PubMed論文

arXiv論文

Crossrefメタデータ

Webページ

PDF

Markdown

Word文書

GitHub README
```

## 設計意図

将来的な

```text
RAG

GraphRAG

Embedding

Knowledge Graph
```

の情報源となる。

論文専用テーブルを設けず、全ての知識ソースをSourceDocumentへ集約する。

## 主な保持情報

```text
ID
ProjectID
SourceType
Provider
Title
URL
DOI
Author情報
メタデータ
作成日時
更新日時
論理削除日時
```

## source_type例

```text
paper
web
pdf
markdown
github
book
```

## provider例

```text
openalex
pubmed
arxiv
crossref
searxng
filesystem
manual
```

---

# citations

## 目的

LLMが利用した根拠を永続化する。

Research Workspaceにおいて最も重要な監査テーブルの一つ。

## 設計意図

回答の再現性を保証する。

将来的に

```text
この結論は何を根拠にしたか？

このレポートはどの論文を引用したか？

どの検索結果が利用されたか？
```

を追跡可能にする。

## 役割

- 出典管理
- 回答根拠管理
- レポート監査
- Hallucination調査

## 主な保持情報

```text
ID
ProjectID
ResearchSessionID
SourceDocumentID
引用本文
作成日時
更新日時
論理削除日時
```

---

# research_artifacts

## 目的

Research Session の成果物を保存する。

## 保存対象

```text
調査結果

分析メモ

レポート

要約

投資分析

技術レビュー
```

## 設計意図

チャット回答ではなく、再利用可能な成果物として保存する。

## 役割

- レポート管理
- 成果物管理
- 生成履歴管理

## 主な保持情報

```text
ID
ProjectID
ResearchSessionID
成果物種別
タイトル
本文
作成日時
更新日時
論理削除日時
```

## artifact_type例

```text
summary

report

analysis

memo

briefing

investment_analysis

technical_review
```

---

# Soft Delete方針

全ての主要テーブルは論理削除を採用する。
また、全てのアプリケーションテーブルは `created_at`、`updated_at`、
`deleted_at` を必須カラムとして持つ。Alembic管理用テーブルは対象外とする。

```text
deleted_at IS NULL
→ 有効

deleted_at IS NOT NULL
→ 削除済み
```

物理削除は原則として行わない。

理由

- 出典監査
- 履歴保全
- レポート再現性維持

を重視するため。

---

# Referential Integrity

各テーブルは関連エンティティのUUIDを通常のカラムとして保持し、データベースの
ForeignKey制約は定義しない。参照先の存在やProject間の整合性はApplication Serviceで
検証する。Repositoryは永続化を担当し、業務上の整合性検証はService Layerに集約する。

---

# 今後追加予定のモデル

## FileAsset

保存ファイル管理。

```text
PDF
Word
Excel
Markdown
画像
```

を管理する。

---

## KnowledgeChunk

RAG用チャンク。

```text
Chunk
Embedding
Metadata
```

を保持する。

---

## GraphNode

GraphRAG用ノード。

---

## GraphEdge

GraphRAG用エッジ。

---

# 設計思想

Research Workspace は単なるチャット履歴保存ではなく、

```text
検索
↓
調査
↓
出典
↓
成果物
↓
知識蓄積
```

を継続的に管理することを目的とする。

将来的な

```text
RAG

GraphRAG

Multi Agent

Research Agent Frontend
```

は全て本データモデルを基盤として構築する。