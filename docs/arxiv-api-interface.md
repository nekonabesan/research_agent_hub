# arXiv API インターフェース調査

調査日: 2026-12-06

## 対象と範囲

本書は次の提供文書に基づき、論文検索に使用する arXiv API のリクエストとレスポンスを整理したものである。記載は提供文書の仕様であり、現在の API の全挙動を実測・保証するものではない。

- [arXiv API User's Manual](./user-manual.html.md): 特に 3.1〜3.4、5.1〜5.2
- [arXiv API Basics](./basics.html.md): Quickstart、Using the arXiv API
- [arXiv API Access](./index.html.md): API 利用時の案内

## 1. 概要

| 項目 | 内容 |
|---|---|
| 用途 | arXiv 論文の検索、ID による取得、メタデータ取得 |
| 検索エンドポイント | `http://export.arxiv.org/api/query` |
| メソッド | `GET` または `POST` |
| レスポンス | Atom 1.0 形式の XML。JSON ではない |
| 文字コード | マニュアルの例は UTF-8 |

マニュアルには HTTP の URL が主に記載されており、日付範囲検索の例には `https://export.arxiv.org/api/query` も記載されている。GET はクエリパラメータを URL に含める。POST は長いパラメータの送信に利用できるが、提供文書の説明は送信形式が明確ではないため、本書では GET の例を示す。

成功時は通常 HTTP 200 と Atom フィードが返る。レスポンスの詳細とエラーについては [3. レスポンス](#3-レスポンス)を参照。

## 2. リクエスト

### 2.1 パラメータ

| パラメータ | 型 | 省略時 | 内容 |
|---|---|---|---|
| `search_query` | 文字列 | なし | 検索対象のフィールド、キーワード、論理演算子などを記述 |
| `id_list` | カンマ区切り文字列 | なし | 取得または絞り込み対象の arXiv ID |
| `start` | 整数 | `0` | 結果全体における取得開始位置。0 始まり |
| `max_results` | 整数 | `10` | 要求する結果件数 |
| `sortBy` | 文字列 | 指定なしの場合、マニュアルは関連度順と説明 | `relevance`、`lastUpdatedDate`、`submittedDate` のいずれか |
| `sortOrder` | 文字列 | マニュアルに明示なし | `ascending` または `descending` |

最初の４項目はマニュアルの Query Interface の表、後の２項目は sort order の説明に基づく。どちらのパラメータも指定しない場合の挙動や、範囲外の値への応答は、提供文書では明確に定義されていない。

### 2.2 `search_query` と `id_list` の組み合わせ

| `search_query` | `id_list` | 取得対象 |
|---|---|---|
| 指定 | 未指定または空 | 検索条件に一致する論文 |
| 未指定または空 | 指定 | リスト内の論文 |
| 指定 | 指定 | リスト内で、さらに検索条件に一致する論文 |

両方を指定した場合は**和集合ではなく絞り込み**となる。いずれも未指定の場合の動作は、提供文書の表では説明されていない。

ID のみを指定すると最新版を取得する。`2406.09246v1` のように `v` とバージョン番号を付けると、そのバージョンを指定できる。ID 指定には `search_query=id:...` よりも、バージョンを適切に扱う `id_list` の利用が推奨されている。

### 2.3 検索フィールド

`search_query` 内では、`フィールド:検索語` の形式を使用できる。

| プレフィックス | 検索対象 |
|---|---|
| `ti` | タイトル |
| `au` | 著者 |
| `abs` | 要旨 |
| `co` | コメント |
| `jr` | 雑誌参照 |
| `cat` | 分野カテゴリ |
| `rn` | レポート番号 |
| `id` | ID。論文の取得には `id_list` を推奨 |
| `all` | 上記フィールドを横断 |

例えば `all:OpenVLA` はフィールド横断検索、`ti:OpenVLA` はタイトルの検索である。提供文書は、フィールド指定なしの任意の自然文がどのように解釈されるかを十分に定義していない。

`submittedDate` は提出日時の範囲指定に使用できる。マニュアルが示す書式は `[YYYYMMDDHHMM TO YYYYMMDDHHMM]` で、24時間表記・分単位・GMT である。

### 2.4 演算子・フレーズ・URL エンコード

| 構文 | 用途 | 例 |
|---|---|---|
| `AND` | 両方の条件に一致 | `au:del_maestro AND ti:checkerboard` |
| `OR` | いずれかの条件に一致 | `ti:checkerboard OR ti:Pyrochlore` |
| `ANDNOT` | 前の条件から後の条件を除外 | `au:del_maestro ANDNOT ti:checkerboard` |
| `( ... )` | 論理式のグループ化 | `au:del_maestro ANDNOT (ti:checkerboard OR ti:Pyrochlore)` |
| `"..."` | 複数語をフレーズとして検索 | `ti:"quantum criticality"` |

URL 内では空白、括弧、引用符などのエンコードが必要である。マニュアルは空白の `+`、括弧の `%28` / `%29`、引用符の `%22` を例示している。クエリ文字列を手で連結する代わりに、HTTP クライアントのパラメータエンコード機能を使うのが安全である。

### 2.5 GET リクエスト例

以下は検索式の例であり、指定した論文が必ず上位に返ることを保証するものではない。

**OpenVLA のタイトル検索:**

```bash
curl -G 'https://export.arxiv.org/api/query' \
  --data-urlencode 'search_query=ti:OpenVLA' \
  --data-urlencode 'start=0' \
  --data-urlencode 'max_results=10' \
  --data-urlencode 'sortBy=relevance'
```

**arXiv ID のみで取得:**

```bash
curl -G 'https://export.arxiv.org/api/query' \
  --data-urlencode 'id_list=2406.09246,2307.15818'
```

**タイトルとカテゴリの組み合わせ:**

```bash
curl -G 'https://export.arxiv.org/api/query' \
  --data-urlencode 'search_query=ti:"vision language action" AND cat:cs.RO' \
  --data-urlencode 'max_results=10'
```

**日付範囲と並べ替え:**

```bash
curl -G 'https://export.arxiv.org/api/query' \
  --data-urlencode 'search_query=au:del_maestro AND submittedDate:[202301010600 TO 202401010600]' \
  --data-urlencode 'sortBy=submittedDate' \
  --data-urlencode 'sortOrder=descending'
```

### 2.6 ページングと利用上の注意

- `start=0&max_results=10`、`start=10&max_results=10` のようにページを取得する。
- マニュアルは、連続する API 呼び出しの間に **3 秒の待機**を入れるよう推奨している。
- 大量取得について、マニュアルは最大 30,000 件、１回あたり最大 2,000 件の分割取得を説明する一方、`max_results` が 30,000 を超える場合に HTTP 400 とも記載している。これらの記述だけから、2,000 件超の要求が必ず拒否されるとは断定できない。1,000 件超になる検索は絞り込み、または小さなページの利用を推奨している。
- 大規模なメタデータ収集には、マニュアルは [OAI-PMH](https://info.arxiv.org/help/oa/index.html) を案内している。
- マニュアルは検索結果の更新頻度を説明した上で、同じクエリの結果をキャッシュするよう推奨している。データ鮮度の要件を考慮して運用する。
- 利用前に [arXiv API Terms of Use](https://info.arxiv.org/help/api/tou.html) を確認する。API Access の文書は、arXiv データ利用の謝辞も求めている。

## 3. レスポンス

### 3.1 Atom フィードの構造

通常のレスポンスは `<feed>` に検索全体のメタデータが入り、その中に論文ごとの `<entry>` が０件以上含まれる。XML の名前空間は次のとおり。

| 名前空間 | URI | 主な用途 |
|---|---|---|
| Atom（デフォルト） | `http://www.w3.org/2005/Atom` | feed、entry、タイトル、著者、リンクなど |
| `opensearch` | `http://a9.com/-/spec/opensearch/1.1/` | 結果件数とページング |
| `arxiv` | `http://arxiv.org/schemas/atom` | arXiv 固有のカテゴリや DOI など |

同名の `<id>`、`<title>`、`<updated>`、`<link>` が feed と entry の両方に存在するため、解析時には階層と名前空間を区別する。

### 3.2 フィード全体の要素

| 要素 | 意味 |
|---|---|
| `feed/title` | 正規化された検索条件を含むフィード名 |
| `feed/id` | クエリを識別する ID。論文 ID ではない |
| `feed/link` | フィードを再取得する URL。マニュアルでは `rel="self"` |
| `feed/updated` | フィードの更新日時。個別論文の更新日時ではない |
| `opensearch:totalResults` | 検索条件に一致する全結果数 |
| `opensearch:startIndex` | 全結果中の取得開始位置 |
| `opensearch:itemsPerPage` | ページの結果件数 |

`totalResults` と実際に受け取った `<entry>` の件数は別物である。`totalResults` は検索全体、`<entry>` は取得ページを表す。

### 3.3 論文ごとの要素

| 要素 | 意味・注意点 |
|---|---|
| `entry/id` | 論文の要旨ページ URL。arXiv ID とバージョンの取得に利用できる |
| `entry/title` | 論文タイトル |
| `entry/summary` | 要旨 |
| `entry/published` | 論文の最初のバージョンの提出・処理日時 |
| `entry/updated` | 取得したバージョンの提出・処理日時。v1 では通常 `published` と同じ |
| `entry/author/name` | 著者名。`author` は著者順に複数存在し得る |
| `entry/author/arxiv:affiliation` | 著者所属。提供されている場合 |
| `entry/category` | 分類。複数存在し得る。`term` と `scheme` を持つ |
| `entry/arxiv:primary_category` | arXiv の主分類。`term` と `scheme` を持つ |
| `entry/arxiv:comment` | 著者コメント |
| `entry/arxiv:journal_ref` | 雑誌参照。提供されている場合 |
| `entry/arxiv:doi` | DOI 情報。提供されている場合 |
| `entry/link` | 要旨ページ、PDF、DOI などへのリンク |

`category` は arXiv、ACM、MSC などの分類を表し得る。**先頭の `category` が主分類だと決めつけず**、主分類が必要な場合は `arxiv:primary_category` を参照する。

DOI については、マニュアル本文の例は生の DOI 文字列を示す一方、付録の説明は解決済み URL と記載している。表記に揺れがあるため、利用側では生 DOI と DOI URL の両方を考慮し、欠落にも対応する。

### 3.4 論文リンク

マニュアルの説明では各論文に最大３種類の `link` があり、属性で区別する。

| `rel` | `title` | 対象 | マニュアル上の存在 |
|---|---|---|---|
| `alternate` | 指定なし | 要旨ページ | 常に存在 |
| `related` | `pdf` | PDF | 常に存在 |
| `related` | `doi` | DOI の解決先 | 任意 |

URL は `href` 属性から取得する。リンクの配列順ではなく `rel` や `title` を参照する。実装上は異常・不完全なレスポンスもあり得るため、取得前に属性と値の存在を確認する。

### 3.5 レスポンスの概略例

以下は**構造を示す模式例**であり、実際の検索結果を転載したものではない。`...` は省略を示す。

```xml
<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/"
      xmlns:arxiv="http://arxiv.org/schemas/atom">
  <title>ArXiv Query: ...</title>
  <id>http://arxiv.org/api/...</id>
  <updated>2026-01-01T00:00:00Z</updated>
  <opensearch:totalResults>100</opensearch:totalResults>
  <opensearch:startIndex>0</opensearch:startIndex>
  <opensearch:itemsPerPage>1</opensearch:itemsPerPage>
  <entry>
    <id>http://arxiv.org/abs/2406.09246v1</id>
    <title>Example paper title</title>
    <summary>Example abstract.</summary>
    <published>2024-01-01T00:00:00Z</published>
    <updated>2024-01-01T00:00:00Z</updated>
    <author><name>Example author</name></author>
    <link rel="alternate" type="text/html"
          href="http://arxiv.org/abs/2406.09246v1"/>
    <link rel="related" title="pdf" type="application/pdf"
          href="http://arxiv.org/pdf/2406.09246v1"/>
    <arxiv:primary_category term="cs.RO"
          scheme="http://arxiv.org/schemas/atom"/>
    <category term="cs.RO" scheme="http://arxiv.org/schemas/atom"/>
  </entry>
</feed>
```

### 3.6 エラー

マニュアルは、API エラーも Atom フィードとして返され、エラーを示す `<entry>` が１件含まれる例を示す。例では `entry/title` が `Error`、`entry/summary` がエラー説明、`entry/link` が詳細への URL である。したがって、`<entry>` が存在するだけでは論文の取得成功と判断できない。

別途、`max_results` が 30,000 を超えるリクエストに対しては HTTP 400 と説明されている。HTTP エラーの検査に加えて Atom 本文のエラーを確認し、XML の解析失敗・必須データ欠落と正常な０件を区別する必要がある。提供文書はすべてのエラーと HTTP ステータスの組み合わせを網羅していない。

## 4. 実装検討時の要点

1. arXiv の `search_query` は構造化された検索式として扱い、他の検索サービス用の自然文をそのまま渡すことと区別する。
2. `id_list` と `search_query` を同時に指定すると交差条件になる。ID のみによる取得も明示的に扱う。
3. 入力のページ数・ソート条件を API パラメータに対応付ける。ソート方向の省略時の挙動は、必要なら別途実測する。
4. Atom の feed と entry、XML 名前空間、複数著者・カテゴリ・リンク、任意項目を区別して解析する。
5. HTTP 失敗、Atom 内のエラー、XML 解析失敗、正常な０件を区別する。
6. ページング時の待機、キャッシュ、サービス利用条件を考慮する。

具体的な既存実装の変更は本書の対象外とする。
