"""메신저 도메인 예외."""


class MessengerError(Exception):
    pass


class MatchNotFoundError(MessengerError):
    pass


class ChatNotAllowedError(MessengerError):
    pass


class RoomNotFoundError(MessengerError):
    pass


class MessageConflictError(MessengerError):
    pass


class InvalidInputError(MessengerError):
    pass


class AiUnavailableError(MessengerError):
    pass


class AiConfirmationRequiredError(MessengerError):
    pass
