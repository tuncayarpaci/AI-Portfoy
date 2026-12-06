from __future__ import annotations


class AppError(Exception):
    def __init__(self, detail: str, status_code: int = 400, code: str = "BAD_REQUEST") -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code
        self.code = code


class InsufficientFundsError(AppError):
    def __init__(self, detail: str = "Yetersiz nakit bakiyesi") -> None:
        super().__init__(detail=detail, status_code=400, code="INSUFFICIENT_FUNDS")


class InsufficientQuantityError(AppError):
    def __init__(self, detail: str = "Yetersiz pozisyon adedi") -> None:
        super().__init__(detail=detail, status_code=400, code="INSUFFICIENT_QUANTITY")


class NotFoundError(AppError):
    def __init__(self, detail: str = "Kayıt bulunamadı") -> None:
        super().__init__(detail=detail, status_code=404, code="NOT_FOUND")


class ConflictError(AppError):
    def __init__(self, detail: str = "İşlem çakışması") -> None:
        super().__init__(detail=detail, status_code=409, code="CONFLICT")


class MarketUnavailableError(AppError):
    def __init__(self, detail: str = "Canlı piyasa verisi geçici olarak kullanılamıyor") -> None:
        super().__init__(detail=detail, status_code=503, code="MARKET_UNAVAILABLE")
