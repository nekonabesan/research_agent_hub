"""
make test TEST_PATH=tests/unit/service/open_web_ui/test_chat_service.py
"""
import pytest
from unittest.mock import AsyncMock

from research_agent.services.open_web_ui.chat_service import ChatService
from research_agent.services.open_web_ui_service import OpenWebUIService


response_data = {
    "id":"7232b23d-28c1-4ea7-8759-f5d2a8033cb0",
    "user_id":"d43a1576-6e37-44b6-8fb1-273ecf147e54",
    "title":"モデル予測制御 ロボティクス",
    "chat":{
        "id":"7232b23d-28c1-4ea7-8759-f5d2a8033cb0",
        "title":"モデル予測制御 ロボティクス",
        "models":["qwen3:latest"],
        "history":{
            "currentId":"cc29c4a0-4e00-4088-adf4-087985b09833",
            "messages":{
                "26caacff-b7e0-4870-b119-f5e0e91a5a1e":{
                    "id":"26caacff-b7e0-4870-b119-f5e0e91a5a1e",
                    "parentId":None,
                    "childrenIds":["0070ce34-c1f5-4832-b8f0-a459d26a550f"],
                    "role":"user",
                    "user":{
                        "id":"d43a1576-6e37-44b6-8fb1-273ecf147e54",
                        "name":"User"
                    },
                    "user_id":"d43a1576-6e37-44b6-8fb1-273ecf147e54",
                    "content":"2025年以降のモデル予測制御とロボティクスに関する研究動向を調査して下さい。論文と公開情報の両方を参照して下さい。",
                    "timestamp":1795093415,"models":["qwen3:latest"]
                },
                "0070ce34-c1f5-4832-b8f0-a459d26a550f":{
                    "id":"0070ce34-c1f5-4832-b8f0-a459d26a550f",
                    "parentId":"26caacff-b7e0-4870-b119-f5e0e91a5a1e",
                    "childrenIds":["0c1d228d-05e4-4c69-b0d2-656cfd2d08f2"],
                    "role":"assistant",
                    "content":"2025年以降のモデル予測制御（MPC）とロボティクスに関する研究動向は、以下の通りです：\n\n### 1. **モデル予測制御（MPC）の進化**\n- **無参照サンプリングベースのMPC**：手作業で作成された歩行パターンや事前に定義された接触シーケンスに依存することなく、創発的な移動（ロコモーション）を可能にするサンプリングベースのMPCが研究されています（[AlphaXiv, 2026](https://www.alphaxiv.org/ja/abs/2511.19204)）。\n- **ニューラルロボットダイナミクス**：自律移動ロボット向けの予測制御器を設計するためには、正確な動力学モデルが不可欠です。物理ベースのモデルは現実世界の影響を捉えきれない一方、データ駆動型モデルは精度が求められる制御に適しています（[AlphaXiv, 2026](https://www.alphaxiv.org/ja/abs/2604.04039)）。\n\n### 2. **ロボティクスの研究動向**\n- **フィジカルAIと汎用ロボット**：2025年以降、フィジカルAIと汎用ロボットの融合が本格化しています。視覚・言語・行動のマルチモーダル統合を進める基盤モデル（VLA/VLM）や、高レベルの言語・タスク計画と低レベルのロボット行動制御を統合する「階層型モデル」が注目されています（[PwC, 2025](https://www.pwc.com/jp/ja/knowledge/column/physical-ai-robotics/general-robot-progress-future.html)）。\n- **Sim-to-Real学習**：シミュレーション環境での学習を現実世界での運用に適用するSim-to-Real学習が進展しています。これにより、ロボットの実世界での適応能力が向上しています。\n- **説明可能AI搭載ロボット**：説明可能AI（Explainable AI）を搭載したロボットが注目されており、ロボットの行動が人間にとって理解可能になることが求められています。\n\n### 3. **大規模モデルとロボティクスの融合**\n- **大規模モデルの活用**：大規模モデル（VLA/VLM）がロボットの高レベルタスク計画や行動制御に活用されています。これにより、ロボットが複雑な環境に適応する能力が向上しています。\n- **モデルの軽量化と高速化**：大規模モデルは推論に時間がかかるため、リアルタイムでのロボット制御には工夫が必要です。モデルの軽量化や推論の高速化が研究されています（[AI Driven, 2025](https://note.com/ai_driven/n/nb07b2bd14138)）。\n\n### 4. **今後の展望**\n- **ヒューマノイドロボット**：ヒューマノイドロボットの研究が加速しており、人間とロボットの協働が進展しています。\n- **スウォーム制御**：複数のロボットが協調して動作するスウォーム制御の研究が進んでおり、大規模なロボット群の制御技術が求められています。\n- **5G/6Gとメタバース連携**：5G/6G技術とメタバースとの連携により、ロボットの遠隔操作や仮想空間での運用が可能になります。\n\nこれらの研究動向は、ロボットの自律性と適応能力を高め、より複雑な環境での運用が可能になることを目指しています。",
                    "done":True,
                    "model":"qwen3:latest",
                    "timestamp":1795093415,
                    "modelIdx":0,
                    "meta":{
                        "task_id":"b8c31cc3-122e-4bd0-9c63-dd05fb7512b0",
                        "response_started_at":1795093415.967638,
                        "response_ended_at":1795093548.21046
                    },
                    "user_id":"d43a1576-6e37-44b6-8fb1-273ecf147e54",
                    "output":[
                        {
                            "type":"message",
                            "id":"msg_b93636acc812482592c00bce",
                            "status":"completed",
                            "role":"assistant",
                            "content":[
                                {
                                    "type":"output_text",
                                    "text":"2025年以降のモデル予測制御（MPC）とロボティクスに関する研究動向は、以下の通りです：\n\n### 1. **モデル予測制御（MPC）の進化**\n- **無参照サンプリングベースのMPC**：手作業で作成された歩行パターンや事前に定義された接触シーケンスに依存することなく、創発的な移動（ロコモーション）を可能にするサンプリングベースのMPCが研究されています（[AlphaXiv, 2026](https://www.alphaxiv.org/ja/abs/2511.19204)）。\n- **ニューラルロボットダイナミクス**：自律移動ロボット向けの予測制御器を設計するためには、正確な動力学モデルが不可欠です。物理ベースのモデルは現実世界の影響を捉えきれない一方、データ駆動型モデルは精度が求められる制御に適しています（[AlphaXiv, 2026](https://www.alphaxiv.org/ja/abs/2604.04039)）。\n\n### 2. **ロボティクスの研究動向**\n- **フィジカルAIと汎用ロボット**：2025年以降、フィジカルAIと汎用ロボットの融合が本格化しています。視覚・言語・行動のマルチモーダル統合を進める基盤モデル（VLA/VLM）や、高レベルの言語・タスク計画と低レベルのロボット行動制御を統合する「階層型モデル」が注目されています（[PwC, 2025](https://www.pwc.com/jp/ja/knowledge/column/physical-ai-robotics/general-robot-progress-future.html)）。\n- **Sim-to-Real学習**：シミュレーション環境での学習を現実世界での運用に適用するSim-to-Real学習が進展しています。これにより、ロボットの実世界での適応能力が向上しています。\n- **説明可能AI搭載ロボット**：説明可能AI（Explainable AI）を搭載したロボットが注目されており、ロボットの行動が人間にとって理解可能になることが求められています。\n\n### 3. **大規模モデルとロボティクスの融合**\n- **大規模モデルの活用**：大規模モデル（VLA/VLM）がロボットの高レベルタスク計画や行動制御に活用されています。これにより、ロボットが複雑な環境に適応する能力が向上しています。\n- **モデルの軽量化と高速化**：大規模モデルは推論に時間がかかるため、リアルタイムでのロボット制御には工夫が必要です。モデルの軽量化や推論の高速化が研究されています（[AI Driven, 2025](https://note.com/ai_driven/n/nb07b2bd14138)）。\n\n### 4. **今後の展望**\n- **ヒューマノイドロボット**：ヒューマノイドロボットの研究が加速しており、人間とロボットの協働が進展しています。\n- **スウォーム制御**：複数のロボットが協調して動作するスウォーム制御の研究が進んでおり、大規模なロボット群の制御技術が求められています。\n- **5G/6Gとメタバース連携**：5G/6G技術とメタバースとの連携により、ロボットの遠隔操作や仮想空間での運用が可能になります。\n\nこれらの研究動向は、ロボットの自律性と適応能力を高め、より複雑な環境での運用が可能になることを目指しています。"
                                }
                            ]
                        }
                    ],
                    "usage":{
                        "incomplete":True
                    },
                    "followUps":[
                        "モデル予測制御の最新論文を具体的にいくつか教えてください。",
                        "ロボティクスの研究で特に注目されている技術はありますか？",
                        "スウォーム制御の実際の応用例を知りたいです。"
                    ]
                },
                "0c1d228d-05e4-4c69-b0d2-656cfd2d08f2":{
                    "id":"0c1d228d-05e4-4c69-b0d2-656cfd2d08f2",
                    "parentId":"0070ce34-c1f5-4832-b8f0-a459d26a550f",
                    "childrenIds":["cc29c4a0-4e00-4088-adf4-087985b09833"],
                    "role":"user",
                    "user":{
                        "id":"d43a1576-6e37-44b6-8fb1-273ecf147e54",
                        "name":"User"
                    },
                    "user_id":"d43a1576-6e37-44b6-8fb1-273ecf147e54",
                    "content":"無参照サンプリングベースのMPCの手法を説明し、どの様な問題に適用されているのかを調査して下さい。",
                    "timestamp":1795164129,
                    "models":["qwen3:latest"]
                },
                "cc29c4a0-4e00-4088-adf4-087985b09833":{
                    "id":"cc29c4a0-4e00-4088-adf4-087985b09833",
                    "parentId":"0c1d228d-05e4-4c69-b0d2-656cfd2d08f2",
                    "childrenIds":[],
                    "role":"assistant",
                    "content":"無参照サンプリングベースのモデル予測制御（Model Predictive Control: MPC）は、手作業で作成された歩行パターンや事前に定義された接触シーケンスに依存することなく、創発的な移動（ロコモーション）を可能にする手法です。この手法は、高レベルの目的をもとに、ランダムなサンプリングを通じて最適な行動を探索します。\n\n### 無参照サンプリングベースのMPCの手法\n\n無参照サンプリングベースのMPCは、以下のような特徴を持っています：\n\n1. **サンプリングベースの最適化**：ランダムなサンプリングを通じて、最適な制御入力を探索します。これにより、複雑な制御問題にも対応できます。\n2. **高レベルの目的の活用**：高レベルの目的（例：移動、バランス維持など）をもとに、サンプリングを通じて最適な行動を生成します。\n3. **モデルの柔軟性**：モデルの精度に依存せず、サンプリングを通じて適応的な制御が可能です。\n\n### 無参照サンプリングベースのMPCの応用\n\n無参照サンプリングベースのMPCは、以下のような分野に応用されています：\n\n1. **ロボットの移動制御**：無参照サンプリングベースのMPCは、ロボットの歩行やジャンプなどの複雑な動作を制御するのに適しています。これにより、ロボットは手作業で作成された歩行パターンに依存せず、創発的な移動が可能になります。\n2. **自律移動ロボット**：自律移動ロボットの制御には、正確な動力学モデルが不可欠です。無参照サンプリングベースのMPCは、このモデルに依存せず、サンプリングを通じて適応的な制御が可能です。\n3. **強化学習との併用**：無参照サンプリングベースのMPCは、強化学習（RL）と併用されることが多く、RL方策をベースラインとして活用し、その上に有限ホライズンのMPCを重畳させる手法が提案されています。\n\n### 無参照サンプリングベースのMPCの課題\n\n無参照サンプリングベースのMPCは、以下の課題があります：\n\n1. **計算コスト**：サンプリングベースの手法は、計算コストが高くなる傾向があります。これにより、リアルタイムでの制御が困難になることがあります。\n2. **モデルの精度**：無参照サンプリングベースのMPCは、モデルの精度に依存せず、サンプリングを通じて適応的な制御が可能です。しかし、モデルの精度が低い場合、制御の精度が低下する可能性があります。\n\n### 無参照サンプリングベースのMPCの今後の展望\n\n無参照サンプリングベースのMPCは、以下の方向で進化が期待されています：\n\n1. **モデルの軽量化と高速化**：計算コストを抑えるために、モデルの軽量化と高速化が求められています。\n2. **大規模モデルとの融合**：大規模モデル（VLA/VLM）との融合により、ロボットの高レベルタスク計画や行動制御に活用されています。\n3. **5G/6Gとメタバース連携**：5G/6G技術とメタバースとの連携により、ロボットの遠隔操作や仮想空間での運用が可能になります。\n\n無参照サンプリングベースのMPCは、ロボットの自律性と適応能力を高め、より複雑な環境での運用が可能になることを目指しています。",
                    "done":True,
                    "model":"qwen3:latest",
                    "modelIdx":0,
                    "timestamp":1795164129,
                    "user_id":"d43a1576-6e37-44b6-8fb1-273ecf147e54",
                    "meta":{
                        "task_id":"8e6503b5-d97a-42ff-ad38-035639752f04",
                        "response_started_at":1795164129.1565375,
                        "response_ended_at":1795164262.3477867
                    },
                    "output":[
                        {
                            "type":"message",
                            "id":"msg_8d85c9df21a94a70b97095a9",
                            "status":"completed",
                            "role":"assistant",
                            "content":[
                                {
                                    "type":"output_text",
                                    "text":"無参照サンプリングベースのモデル予測制御（Model Predictive Control: MPC）は、手作業で作成された歩行パターンや事前に定義された接触シーケンスに依存することなく、創発的な移動（ロコモーション）を可能にする手法です。この手法は、高レベルの目的をもとに、ランダムなサンプリングを通じて最適な行動を探索します。\n\n### 無参照サンプリングベースのMPCの手法\n\n無参照サンプリングベースのMPCは、以下のような特徴を持っています：\n\n1. **サンプリングベースの最適化**：ランダムなサンプリングを通じて、最適な制御入力を探索します。これにより、複雑な制御問題にも対応できます。\n2. **高レベルの目的の活用**：高レベルの目的（例：移動、バランス維持など）をもとに、サンプリングを通じて最適な行動を生成します。\n3. **モデルの柔軟性**：モデルの精度に依存せず、サンプリングを通じて適応的な制御が可能です。\n\n### 無参照サンプリングベースのMPCの応用\n\n無参照サンプリングベースのMPCは、以下のような分野に応用されています：\n\n1. **ロボットの移動制御**：無参照サンプリングベースのMPCは、ロボットの歩行やジャンプなどの複雑な動作を制御するのに適しています。これにより、ロボットは手作業で作成された歩行パターンに依存せず、創発的な移動が可能になります。\n2. **自律移動ロボット**：自律移動ロボットの制御には、正確な動力学モデルが不可欠です。無参照サンプリングベースのMPCは、このモデルに依存せず、サンプリングを通じて適応的な制御が可能です。\n3. **強化学習との併用**：無参照サンプリングベースのMPCは、強化学習（RL）と併用されることが多く、RL方策をベースラインとして活用し、その上に有限ホライズンのMPCを重畳させる手法が提案されています。\n\n### 無参照サンプリングベースのMPCの課題\n\n無参照サンプリングベースのMPCは、以下の課題があります：\n\n1. **計算コスト**：サンプリングベースの手法は、計算コストが高くなる傾向があります。これにより、リアルタイムでの制御が困難になることがあります。\n2. **モデルの精度**：無参照サンプリングベースのMPCは、モデルの精度に依存せず、サンプリングを通じて適応的な制御が可能です。しかし、モデルの精度が低い場合、制御の精度が低下する可能性があります。\n\n### 無参照サンプリングベースのMPCの今後の展望\n\n無参照サンプリングベースのMPCは、以下の方向で進化が期待されています：\n\n1. **モデルの軽量化と高速化**：計算コストを抑えるために、モデルの軽量化と高速化が求められています。\n2. **大規模モデルとの融合**：大規模モデル（VLA/VLM）との融合により、ロボットの高レベルタスク計画や行動制御に活用されています。\n3. **5G/6Gとメタバース連携**：5G/6G技術とメタバースとの連携により、ロボットの遠隔操作や仮想空間での運用が可能になります。\n\n無参照サンプリングベースのMPCは、ロボットの自律性と適応能力を高め、より複雑な環境での運用が可能になることを目指しています。"
                                }
                            ]
                        }
                    ],
                    "usage":{
                        "incomplete":True
                    },
                        "followUps":[
                            "無参照サンプリングベースのMPCの計算コストを減らすための具体的な技術はありますか？",
                            "無参照サンプリングベースのMPCを用いたロボットの実際の実験例はありますか？",
                            "大規模モデルと無参照サンプリングベースのMPCを組み合わせる際の課題は何ですか？"
                        ]
                }
            },
            "messages":[
                {
                    "role":"user",
                    "content":"2025年以降のモデル予測制御とロボティクスに関する研究動向を調査して下さい。\n論文と公開情報の両方を参照して下さい。",
                    "user_id":"d43a1576-6e37-44b6-8fb1-273ecf147e54",
                    "user":{
                        "id":"d43a1576-6e37-44b6-8fb1-273ecf147e54",
                        "name":"User"
                    }
                }
            ],
            "files":[],
            "tags":[],
            "timestamp":1795093415922,
            "share_mode":"continue"
        },
        "updated_at":1795164262,
        "created_at":1795093415,
        "share_id":None,
        "archived":False,
        "pinned":False,
        "meta":{
            "tags":["robotics","artificial_intelligence","technology"]
        },
        "variables":{},
        "folder_id":None,
        "tasks":None,
        "summary":None,
        "current_message_id":"cc29c4a0-4e00-4088-adf4-087985b09833",
        "context_usage":None
    }
}


@pytest.mark.asyncio
async def test_health():
    service = ChatService()
    result = await service.health()
    assert result == {
        "message": "Chat endpoint"
    }

@pytest.mark.asyncio
async def test_get_list_chats():
    service = ChatService()
    result = await service.get_list_chats()
    assert isinstance(result, dict)

@pytest.mark.asyncio
async def test_get_chats(monkeypatch: pytest.MonkeyPatch):
    # 前回のエラー通り、実際のAPIはリスト（またはラップした辞書）を返す
    mock_response = [
        {"id": "7232b23d-28c1-4ea7-8759-f5d2a8033cb0", "title": "モデル予測制御 ロボティクス"}
    ]
    mock_get = AsyncMock(return_value=mock_response)
    monkeypatch.setattr(OpenWebUIService, "get_request", mock_get)
    # ChatService は get_list_chats 内で get_request の結果の最初の要素を返すため、mock_response はリストで返す
    service = ChatService()
    result = await service.get_list_chats()
    # 正しいエンドポイントが呼ばれたか検証
    mock_get.assert_awaited_once_with("/api/v1/chats/")
    assert isinstance(result, dict)
    assert "chats" in result
    assert result["chats"][0]["id"] == "7232b23d-28c1-4ea7-8759-f5d2a8033cb0"


@pytest.mark.asyncio
async def test_get_chats(monkeypatch: pytest.MonkeyPatch):
    # ChatService は get_chats 内で get_request の結果をそのまま返すため、mock_response は辞書で返す
    chat_id = "7232b23d-28c1-4ea7-8759-f5d2a8033cb0"
    mock_response = response_data
    mock_get = AsyncMock(return_value=mock_response)
    monkeypatch.setattr(OpenWebUIService, "get_request", mock_get)

    service = ChatService()
    result = await service.get_chats(chat_id)

    assert isinstance(result, dict)
    assert "chat" in result
    assert isinstance(result["chat"], dict)
    assert result["chat"]["id"] == chat_id
    # 正しいエンドポイントが呼ばれたかも検証できる
    mock_get.assert_awaited_once_with(f"/api/v1/chats/{chat_id}")