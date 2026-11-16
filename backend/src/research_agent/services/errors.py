class ChatFailure(Exception):
    """内部例外を公開せず、APIへ返すエラー情報を保持する。"""

    def __init__(self, code: str, message: str, http_status: int, retryable: bool) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.retryable = retryable
