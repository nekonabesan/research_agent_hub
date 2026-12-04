from research_agent.models.agents.state import (
    AgentOutput,
    ResearchGraphState,
)


class FinalizeNode:

    async def __call__(
        self,
        state: ResearchGraphState,
    ) -> ResearchGraphState:
        """
        エージェントの出力を集約し、最終コンテンツと終了イベントを含む状態を返す

        Args:
            state: エージェントの出力と既存のイベントを含む状態

        Returns:
            最終コンテンツと終了イベントを含む状態
        """
        # エージェントの出力を取得する
        agent_outputs = state.get(
            "agent_outputs",
            [],
        )
        # 既存のイベントをコピーして保持する
        events = list(
            state.get(
                "events",
                [],
            )
        )
        # エージェントの出力から最終コンテンツを集約する
        final_parts: list[str] = []
        # 各エージェントの出力から空でないコンテンツを収集する
        for output in agent_outputs:
            # エージェントの出力からコンテンツを取得する
            content = output.content
            # 空でないコンテンツを集約リストに追加する
            if content.strip():
                final_parts.append(content)
        # 集約されたコンテンツを結合する
        final_content = "\n\n".join(
            final_parts
        )
        # 集約されたコンテンツがある場合のみイベントに追加する
        if final_content:
            # 集約されたコンテンツをイベントに追加する
            events.append(
                {
                    "kind": "content",
                    "content": final_content,
                    "calls": [],
                    "usage": None,
                }
            )
        # 終了イベントを追加する
        events.append(
            {
                "kind": "finish",
                "content": "stop",
                "calls": [],
                "usage": None,
            }
        )
        # 集約されたコンテンツと終了イベントを含む最終状態を返す
        return {
            **state,
            "current_node": "finalize",
            "events": events,
        }
