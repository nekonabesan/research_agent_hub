# search_papers の検索品質に関する実装調査

調査日: 2026-12-06（日本時間）  
対象: 指定された `ollama-verify-001` スレッドの保存済みチェックポイント、MCP コンテナログ、および調査時点の実装

## 要約

- 実際に `search_papers` に渡された３クエリでは、arXiv 側に自然文風のクエリがそのまま渡されていた。`OpenVLA Kim et al. 2024` の arXiv 上位10件には OpenVLA がなく、KIMS-NaI や Big Bang Nucleosynthesis が含まれていた。
- OpenAlex のキーワード検索上位には OpenVLA と RT-2 がそれぞれ１位に存在した。一方、`π0 Physical Intelligence GR00T 2025-2026` の１位は VLA 固有の論文ではない *Artificial Intelligence Index Report 2026* だった。
- 統合は共通の関連度評価を行わず、arXiv の `relevance_score=None` を 0 として扱う。GR00T N1 は arXiv １位だったが、統合後は21位だった。`max_results=10` にもかかわらず、実際には29〜30件が返された。
- `merge_papers` は DOI・PDF URL・タイトルを順に**照合**するのではなく、各レコードから最初の非空キーを１つ選ぶ。実際の OpenVLA と RT-2 の OpenAlex/arXiv メタデータを使った検証では、同一論文がそれぞれ２件残った。
- 対象の実行では、RT-2 と OpenVLA はそれぞれ検索結果１位から PDF 取得を試みたが、両方失敗した。保存された該当 ResearchAgent の履歴には `read_container_file` の呼び出しがない。理由の内部推論は保存されておらず、選抜理由は断定できない。

**注意**: 無関係な arXiv 論文の混入は実測したが、この３検索に限れば統合後の上位10件はすべて OpenAlex 由来である。Big Bang Nucleosynthesis や KIMS-NaI が統合後上位10位に入ったとは確認できない。OpenAlex の無関係な文献が上位に入る別の問題と区別する。

## 1. 入力と証拠の範囲

入力質問:

> ロボットマニピュレーション向けの Vision-Language-Action (VLA) モデルについて、(1) OpenVLA (Kim et al., 2024) と (2) RT-2 (Brohan et al., 2023) の2つの論文を本文からアクション表現・学習目的関数・アーキテクチャの観点で比較し、さらに(3) 2025年〜2026年に公開された最新のオープンソースVLAモデル（π0 / Physical Intelligence や GR00T など）の実装動向もWeb検索して統合レポートを作成してください。

同じスレッド ID は過去にも使われ、同一質問のチェックポイントが５回分存在した。本報告の３検索は、2026-12-05 22:55〜23:20 JST に実行された `research_agent:e4b175ee-9388-a511-cc43-08dc44dd8b6d` の記録である。実行時ログは UTC で 13:56、14:05、14:11 の検索を示す。保存済みツール結果を優先し、現在の再検索を過去の結果と混同しない。

証拠の取得元:

1. PostgreSQL の `checkpoints` / `checkpoint_blobs` を読み取り専用で参照し、該当スレッドの Supervisor 指示、ResearchAgent のツール呼び出しと検索結果を復元。
2. MCP コンテナログで各検索の arXiv ID、OpenAlex ID の順序、統合件数を照合。
3. arXiv API へ保存済み ID を指定してカテゴリを補完。**カテゴリは調査時点の API 値**であり、履歴の正規化結果には保存されていない。
4. 検索構文の比較と実メタデータを用いた重複判定の再現は、既存サービスへの読み取り専用の追加検証として実施。ソースコードは変更していない。

## 2. Supervisor と検索クエリ

該当 ResearchAgent の Supervisor 指示:

> Search OpenAlex for "RT-2 Brohan et al. 2023" and extract action representation, learning objective function, and architecture details from the paper

その後、ResearchAgent が実際に呼んだ `search_papers` の順序は次のとおり。すべて `max_results=10`。

| 順 | 実際の query | 由来 |
|---:|---|---|
| 1 | `RT-2 Brohan et al. 2023` | 上記の Supervisor 指示に含まれる文字列 |
| 2 | `OpenVLA Kim et al. 2024` | ResearchAgent が追加した検索。該当タスクの指示自体は RT-2 |
| 3 | `π0 Physical Intelligence GR00T 2025-2026` | ResearchAgent が追加した検索。該当タスクの指示自体は RT-2 |

Supervisor は英語のキーワード・タイトル・著者名を指示するようプロンプトで要求するが、コードによる翻訳や正規化ではなく LLM の生成に依存する（[supervisor.py](../backend/src/research_agent/agents/supervisor.py#L44)）。ResearchAgent も英語で検索し、失敗時に絞り込むよう促されるが、クエリを検証・変換する決定的処理はない（[research_agent.py](../backend/src/research_agent/agents/research_agent.py#L26)）。`π0` を含む３番目のクエリも、指示の厳密な英語キーワード制約がプログラムで強制されていない例である。

## 3. OpenAlex 上位10件と統合後上位10件

`search_papers` は各クエリで `KEYWORD`（`search`）を先に、`SEMANTIC`（`search.semantic`）を次にそれぞれ10件要求する。ログの両呼び出しの ID 順、保存済みの統合結果の ID・スコアを照合したところ、**以下の上位10件はいずれも KEYWORD 由来で、統合後の順位と一致**した。SEMANTIC も各10件受信しており、統合順位11位以下に現れるが、キーワードとセマンティックのスコアは同一スケールである保証を本実装では確認していない。

以下の値は保存済み `relevance_score`。空欄や SEMANTIC 由来を混ぜた推測値ではない。

### 3.1 `RT-2 Brohan et al. 2023`

| 順位 | タイトル | relevance_score | モード |
|---:|---|---:|---|
| 1 | RT-2: Vision-Language-Action Models Transfer Web Knowledge to Robotic Control | 25.747791 | KEYWORD |
| 2 | RT-H: Action Hierarchies using Language | 21.855711 | KEYWORD |
| 3 | RT-1: Robotics Transformer for Real-World Control at Scale | 20.86024 | KEYWORD |
| 4 | Open X-Embodiment: Robotic Learning Datasets and RT-X Models | 20.538364 | KEYWORD |
| 5 | RT-Trajectory: Robotic Task Generalization via Hindsight Trajectory Sketches | 19.466356 | KEYWORD |
| 6 | RT-Affordance: Affordances are Versatile Intermediate Representations for Robot Manipulation | 18.287622 | KEYWORD |
| 7 | RT-2: Vision-Language-Action Models for Generalizable Robotic Control: A Comprehensive Review | 17.12601 | KEYWORD |
| 8 | RT-Sketch: Goal-Conditioned Imitation Learning from Hand-Drawn Sketches | 16.053032 | KEYWORD |
| 9 | CLIP-RT: Learning Language-Conditioned Robotic Policies from Natural Language Supervision | 15.381121 | KEYWORD |
| 10 | Bringing the RT-1-X Foundation Model to a SCARA robot | 14.766936 | KEYWORD |

### 3.2 `OpenVLA Kim et al. 2024`

| 順位 | タイトル | relevance_score | モード |
|---:|---|---:|---|
| 1 | OpenVLA: An Open-Source Vision-Language-Action Model | 48.724907 | KEYWORD |
| 2 | Emergent World Representations in OpenVLA | 45.104378 | KEYWORD |
| 3 | Is OpenVLA Truly Robust? A Systematic Evaluation of Positional Robustness | 35.45093 | KEYWORD |
| 4 | Early Warning Signals for OpenVLA Failure under Visual Distribution Shift | 34.197006 | KEYWORD |
| 5 | RL Bootstrapping of OpenVLA-OFT for a Novel Robot Embodiment | 33.2016 | KEYWORD |
| 6 | Enhancing Linguistic Generalization of VLA: Fine-Tuning OpenVLA via Synthetic Instruction Augmentation | 31.173674 | KEYWORD |
| 7 | TraceVLA: Visual Trace Prompting Enhances Spatial-Temporal Awareness for Generalist Robotic Policies | 19.005175 | KEYWORD |
| 8 | IA física y modelos fundacionales para robótica: la brecha de generalización, los pilotos de humanoides y el vacío normativo de la estabilidad dinámica (2024–2026) / Physical AI and foundation models for robotics: the generalization gap, humanoid pilots and the regulatory gap of dynamic stability (2024–2026) | 17.123577 | KEYWORD |
| 9 | VLA-RL: Towards Masterful and General Robotic Manipulation with Scalable Reinforcement Learning | 14.697528 | KEYWORD |
| 10 | HAMSTER: Hierarchical Action Models For Open-World Robot Manipulation | 14.605221 | KEYWORD |

### 3.3 `π0 Physical Intelligence GR00T 2025-2026`

| 順位 | タイトル | relevance_score | モード |
|---:|---|---:|---|
| 1 | Artificial Intelligence Index Report 2026 | 33.566177 | KEYWORD |
| 2 | GroundingPI: A Grounding Foundation Model towards Physical Intelligence with Visual Primitives | 29.74332 | KEYWORD |
| 3 | Towards Trustworthy Physical Intelligence: From Theory to Practice Across the Life Cycle | 28.207699 | KEYWORD |
| 4 | Towards Trustworthy Physical Intelligence: From Theory to Practice Across Life Cycle | 28.008144 | KEYWORD |
| 5 | PhysBrain: Human Egocentric Data as a Bridge from Vision Language Models to Physical Intelligence | 24.263926 | KEYWORD |
| 6 | A systematic review of embodied intelligence: concepts, technologies, applications, evaluation and challenges | 23.135157 | KEYWORD |
| 7 | SpatioLM: Towards General Physical Spatial Intelligence in Vision-Language Models | 23.108591 | KEYWORD |
| 8 | Self-Evolving Coding Agents: From Digital Programs to Physical-World Intelligence | 22.803444 | KEYWORD |
| 9 | Towards Agentic Embodied Intelligence | 19.01853 | KEYWORD |
| 10 | Has GPT-6-Astra Achieved Embodied Intelligence? | 18.446024 | KEYWORD |

３位と４位はタイトルがよく似ているが DOI が異なる。著者等の照合が未実施のため、同一論文とは断定しない。

## 4. arXiv 検索上位10件

順位・タイトル・ID は保存済み検索結果と当時の ID ログを突き合わせたもの。カテゴリは調査時点で arXiv API の `primary_category` を ID 指定で再取得した。実装は `entry.tags[0]` を一時的に読むものの、`OpenAlexWork` 変換時にカテゴリを保持しない（[arxiv_search_service.py](../mcp/src/research_agent_mcp/services/arxiv_search_service.py#L77)、[arxiv_mapper.py](../mcp/src/research_agent_mcp/services/arxiv/arxiv_mapper.py#L33)）。したがって、以下のカテゴリは当時のツール出力を復元したものではない。

### 4.1 `RT-2 Brohan et al. 2023`

| arXiv順位 | タイトル | arXiv ID | カテゴリ |
|---:|---|---|---|
| 1 | Big Bang Nucleosynthesis Initial Conditions: Revisiting Wagoner et al. (1967) | 2104.10311v1 | astro-ph.CO |
| 2 | On the sensitivity of extracting the astrophysical cross section factor of the 12C(a,g) reaction from existing data [Comment on Schuermann et al. Phys. Lett. B711(2012)35] | 1506.04501v1 | nucl-ex |
| 3 | Overview of AuTexTification at IberLEF 2023: Detection and Attribution of Machine-Generated Text in Multiple Domains | 2309.11285v1 | cs.CL |
| 4 | In response to the comments by Murphy et al. (arxiv:0708.3677) | 0711.1742v2 | astro-ph |
| 5 | Comment on "Investigation of the anisotropic distribution of microdosimetric quantities in the vicinity of X-ray-irradiated gold nanoparticles" by Derrien et al. [Radiation Physics and Chemistry 213, 111232 (2023)] | 2312.06785v1 | physics.med-ph |
| 6 | A Response to paper Critical Evaluation of Studies Alleging Evidence for Technosignatures in the POSS1-E Photographic Plates by Watters et al. (2026) | 2602.15171v2 | astro-ph.IM |
| 7 | Gai Reply to Comment by Schumann et al. (arXiv:1904.03023v1) | 1905.06999v2 | nucl-ex |
| 8 | Howes et al. Reply | 0812.2493v1 | astro-ph |
| 9 | Reply to Comment by D. Spemann et al [EPL 98 (2012) 57006, arXiv:1204.2992] | 1206.4499v1 | cond-mat.mes-hall |
| 10 | Automated 3D Segmentation of Kidneys and Tumors in MICCAI KiTS 2023 Challenge | 2310.04110v1 | cs.CV |

### 4.2 `OpenVLA Kim et al. 2024`

| arXiv順位 | タイトル | arXiv ID | カテゴリ |
|---:|---|---|---|
| 1 | HyperCLOVA X Technical Report | 2404.01954v2 | cs.CL |
| 2 | Understanding internal backgrounds of NaI(Tl) crystals toward a 200~kg array for the KIMS-NaI experiment | 1510.04519v2 | physics.ins-det |
| 3 | Big Bang Nucleosynthesis Initial Conditions: Revisiting Wagoner et al. (1967) | 2104.10311v1 | astro-ph.CO |
| 4 | On the sensitivity of extracting the astrophysical cross section factor of the 12C(a,g) reaction from existing data [Comment on Schuermann et al. Phys. Lett. B711(2012)35] | 1506.04501v1 | nucl-ex |
| 5 | Some Remarks on Kim-dividing in NATP Theories | 2211.04213v4 | math.LO |
| 6 | Status of the KIMS-NaI experiment | 1511.00023v1 | physics.ins-det |
| 7 | NTU-NPU System for Voice Privacy 2024 Challenge | 2410.02371v1 | eess.AS |
| 8 | In response to the comments by Murphy et al. (arxiv:0708.3677) | 0711.1742v2 | astro-ph |
| 9 | Team HYU ASML ROBOVOX SP Cup 2024 System Description | 2407.11365v1 | eess.AS |
| 10 | Kim 3: an Ultra-faint Star Cluster in the Constellation of Centaurus | 1512.03530v2 | astro-ph.GA |

### 4.3 `π0 Physical Intelligence GR00T 2025-2026`

| arXiv順位 | タイトル | arXiv ID | カテゴリ |
|---:|---|---|---|
| 1 | GR00T N1: An Open Foundation Model for Generalist Humanoid Robots | 2503.14734v2 | cs.RO |
| 2 | Machine learning for the LHC physics program: a 2025-2026 stocktake | 2609.32874v1 | hep-ph |
| 3 | Thermodynamic Limits of Physical Intelligence | 2602.05463v2 | cs.LG |
| 4 | Tests of Machine Intelligence | 0712.3825v1 | cs.AI |
| 5 | Compression, The Fermi Paradox and Artificial Super-Intelligence | 2110.01835v1 | cs.AI |
| 6 | Creative Problem Solving in Artificially Intelligent Agents: A Survey and Framework | 2204.10358v1 | cs.AI |
| 7 | Artificial Intelligence as Game Changer in Cybersecurity: What We Learned in 2025-2026, and how this is relevant for Africa | 2606.20102v1 | cs.CY |
| 8 | Intelligent behavior depends on the ecological niche: Scaling up AI to human-like intelligence in socio-cultural environments | 2103.06769v1 | cs.AI |
| 9 | The Artificial Scientist: Logicist, Emergentist, and Universalist Approaches to Artificial General Intelligence | 2110.01831v1 | cs.AI |
| 10 | A Review on Explainable Artificial Intelligence for Healthcare: Why, How, and When? | 2304.04780v1 | cs.LG |

## 5. 統合・重複判定

### 件数と順位

| query | OpenAlex 統合前入力 | arXiv 入力 | 最終件数 | 入力との差 |
|---|---:|---:|---:|---:|
| RT-2 Brohan et al. 2023 | 20 | 10 | 29 | 1 |
| OpenVLA Kim et al. 2024 | 20 | 10 | 30 | 0 |
| π0 Physical Intelligence GR00T 2025-2026 | 20 | 10 | 30 | 0 |

ログの `SEARCH_PAPERS openalex=... arxiv=... merged=...` に基づく。差は同一キーの上書き・除外やキー欠落を含む**件数差**であり、直ちに正しい重複除去数とは言えない。RT-2 検索では arXiv 10件すべてが追加ログに記録され、OpenAlex 側はログで20 ID が確認される一方、最終結果では19件である。したがって差の１件は OpenAlex 側の統合キー衝突等による減少であり、arXiv と OpenAlex 間の重複が１件除去されたと判断できない。

統合後上位10件は各クエリとも第３節の表と同じ。特に GR00T N1 は arXiv １位から統合21位、OpenVLA クエリの KIMS-NaI は arXiv ２位から統合22位、RT-2 クエリの Big Bang は arXiv １位から統合20位に移動した。

実装は [search_papers_service.py](../mcp/src/research_agent_mcp/services/search_papers_service.py#L39) で同じ `query` を arXiv と OpenAlex に渡し、[同ファイル](../mcp/src/research_agent_mcp/services/search_papers_service.py#L139) で `(relevance_score or 0, cited_by_count or 0)` の降順にする。arXiv は [arxiv_mapper.py](../mcp/src/research_agent_mcp/services/arxiv/arxiv_mapper.py#L37) で両値が `None` のため、今回のように OpenAlex に正のスコアがある場合、arXiv は後方へ寄る。常にすべての arXiv が OpenAlex より下になるという意味ではない。

### DOI / PDF URL / Title

実際の実装は `doi or pdf_url or title.lower()` の単一キー比較である（[search_papers_service.py](../mcp/src/research_agent_mcp/services/search_papers_service.py#L95)）。両レコードが異なる種類のキーを持つ場合、後段の URL やタイトルは比較されない。DOI の `https://doi.org/` と生 DOI、大小文字、arXiv PDF のバージョン違いも正規化されない。

次は**今回の検索に同時に返ったペアではなく**、保存済み OpenAlex レコードと、ID 指定で別途取得した arXiv レコードを入力にした再現実験である。

| 同一論文 | OpenAlex 側キー | arXiv 側キー | 実行結果 |
|---|---|---|---|
| OpenVLA | `https://doi.org/10.48550/arxiv.2406.09246` | `https://arxiv.org/pdf/2406.09246v3` | ２件入力 → ２件残存 |
| RT-2 | `https://doi.org/10.48550/arxiv.2307.15818` | `https://arxiv.org/pdf/2307.15818v1` | ２件入力 → ２件残存 |

両ペアともタイトルは一致し、arXiv 側 DOI は未設定だった。現行テストは同種キーどうしの一致を対象としており、異なるキー種別で同一タイトルになる場合を検証していない（[test_search_papers_service.py](../mcp/tests/unit/service/test_search_papers_service.py)）。

## 6. ResearchAgent の選抜・PDF 取得・本文読解

| 操作 | 対象 | 検索結果上の順位 | 実際の結果 |
|---|---|---:|---|
| `get_pdf` | RT-2、`https://arxiv.org/pdf/2307.15818` | RT-2 クエリ統合１位 | `failed`、`document_id=null`、`Download response not captured` |
| `get_pdf` | OpenVLA、`https://raw.githubusercontent.com/mlresearch/v270/main/assets/kim25c/kim25c.pdf` | OpenVLA クエリ統合１位 | `failed`、`document_id=null`、download timeout |
| `read_container_file` | なし | — | 該当 ResearchAgent の保存履歴に呼び出しなし |
| `get_pdf` | GR00T N1 | 統合21位 | 該当 ResearchAgent の保存履歴に呼び出しなし |

選抜の明示的な理由はツール呼び出し履歴に保存されていない。両論文はユーザーの指定対象で、かつ各検索１位だったことは確認できるが、それが LLM の実際の選抜理由だったとまでは断定できない。GR00T が選抜されなかった理由も不明である。

現行実装では選抜や本文読解は [research_agent.py](../backend/src/research_agent/agents/research_agent.py#L33) のプロンプトと LLM のツール選択に委ねられ、候補のタイトル・著者・年・関連性を機械的に検証するロジックはない。ツール実行の詳細は同エージェント内にあり、親へは最終メッセージだけを返す（[同ファイル](../backend/src/research_agent/agents/research_agent.py#L107)）。PDF 失敗は検索品質とは別の障害であり、本文に基づく比較を裏付けられない要因である。

同一 thread ID の再利用によって過去の `agent_outputs` が残り、Supervisor や ResearchAgent の判断材料に含まれ得る（[state.py](../backend/src/research_agent/models/agents/state.py#L51)、[research_agent.py](../backend/src/research_agent/agents/research_agent.py#L69)）。実際、該当 ResearchAgent の入力には以前の回答が含まれていた。履歴が選抜に与えた影響の大きさは未検証である。

## 7. 原因の推定と検証結果

1. **arXiv 固有の検索式への変換不足 — 実測済み。** [arxiv_search_service.py](../mcp/src/research_agent_mcp/services/arxiv_search_service.py#L57) は自然文風クエリを `search_query` にそのまま設定する。調査時に同じ `OpenVLA Kim et al. 2024` を arXiv に再送すると第4.2節と同じ10件だった。一方、`all:OpenVLA` では OpenVLA 本論文が２位に現れた。これは有用な対照例であり、すべてのクエリに単一の `all:` 式が最適だと証明するものではない。`et al.`・年・著者などのトークンが混入にどう寄与したかの単独寄与は未測定。
2. **検索モード・ソース間のランキング不整合 — 実装と順位で確認。** OpenAlex の KEYWORD と SEMANTIC の `relevance_score` を直接比較し、さらに arXiv の未知スコアを 0 として統合する（[openalex_service.py](../mcp/src/research_agent_mcp/services/openalex_service.py#L225)、[search_papers_service.py](../mcp/src/research_agent_mcp/services/search_papers_service.py#L139)）。GR00T N1 の１位→21位が具体例。スコアのスケール差が全ケースで品質を悪化させるかは未検証。
3. **件数制限と候補検証の不足 — 実測済み。** `max_results=10` は各ソースの要求件数として使われ、マージ後に10件へ制限されない。複数モデル・年・組織を混在させた３番目の検索では、OpenAlex 上位にも広義の AI や近接領域の文献が混入した。タイトル照合・対象モデル・年・カテゴリによる選抜はない。
4. **異種識別子による重複漏れ — 個別実験で確認。** DOI 優先の単一キー比較により、タイトルが一致する OpenVLA/RT-2 の２ソースの記録が重複したまま残った。ただし、当時の３検索で同一の両レコードが一緒に返った証拠はない。
5. **判断の再現性不足 — 実装で確認。** クエリ・結果・選抜・取得理由が親の構造化成果物として保存されない。今回のようにサブグラフのチェックポイントが残っていれば履歴を追えるが、運用ログだけではクエリと結果順位の対応や選抜理由が分からない。

## 8. 修正提案（実装は未変更）

優先度順:

1. **ソース別クエリ生成**: タイトル／モデル名／著者／年／arXiv ID を構造化し、OpenAlex 用と arXiv 用の検索式に別々に変換する。特定論文は ID または正確なタイトルを優先し、モデルごとに検索を分離する。`all:OpenVLA` の対照例だけで一般化せず、RT-2・π0・GR00T、記号、著者、年を含む回帰データで比較する。
2. **ソース別順位の融合**: 直接スコアを混ぜず、ソース別の順位に基づく融合や共通リランカーを評価する。未知スコアを無条件に０として扱わず、GR00T のような有力候補が埋もれないことを確認する。必要に応じてモデル名・タイトル一致やカテゴリを評価に取り入れる。
3. **多段の重複照合**: DOI の正規化、arXiv ID の抽出とバージョン除去、URL の正規化を行い、各識別子を独立に照合した後、必要に応じタイトル・著者・年で慎重に候補を照合する。誤統合を避けるテストと、既存の DOI/PDF/タイトル単一一致に加え、上記 OpenVLA・RT-2 の実例を追加する。
4. **件数とスキーマの契約を明確化**: `max_results` は最終件数に適用し、ソース別取得件数は別の上限として扱う。arXiv ID・カテゴリ・ソース・元順位・元スコアの保存を検討し、失敗時はソースごとの状態を明示する。
5. **論文選抜と証拠の記録**: 指定論文のタイトル・ID・著者を検証してから PDF 取得へ進み、候補順位、選択理由、取得・読解の成功／失敗を構造化して残す。本文未取得の場合は本文を根拠とする比較を行わない。必要に応じ PDF の代替 URL を明示的に探索する。
6. **再現性の確保**: 別リクエストには新規 thread ID を使う、または履歴の継続範囲を明示する。クエリ、ソース別順位、統合順位、件数、選抜・PDF 結果を関連付けて保存し、今回の再現ケースを評価セットに加える。

評価は、対象論文の Recall@10・MRR、無関係候補率、重複漏れ／誤統合、PDF 取得・本文読解率を、同一の固定入力と保存済みソース結果で測る。新しいクエリ・ランキング方式は既存動作と比較してから採用する。
