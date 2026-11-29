"""Standard chess rules, independent of any graphics.

Squares are (file, rank) tuples with values 0-7: (0, 0) is a1, (7, 7) is h8.
Pieces are two-character strings: colour ('w' or 'b') + type
('P', 'N', 'B', 'R', 'Q', 'K'), for example 'wK' or 'bP'.

This is the place to change when you start adding your own rules:
  * _pseudo_moves()        -> how each piece moves
  * is_square_attacked()   -> what counts as attacking a square (check)
  * _push()                -> what happens on the board when a move is made
  * _update_result()       -> how the game ends
"""

from collections import Counter
from dataclasses import dataclass
from typing import Optional, Tuple

Square = Tuple[int, int]

WHITE, BLACK = "w", "b"
PROMOTION_PIECES = "QRBN"
FILES = "abcdefgh"

KNIGHT_STEPS = [(1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)]
KING_STEPS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
ROOK_DIRECTIONS = [(1, 0), (-1, 0), (0, 1), (0, -1)]
BISHOP_DIRECTIONS = [(1, 1), (1, -1), (-1, 1), (-1, -1)]

# Corner square -> castling right that is lost when anything moves from/to it.
CASTLING_CORNERS = {(7, 0): "K", (0, 0): "Q", (7, 7): "k", (0, 7): "q"}


def opponent(color: str) -> str:
    return BLACK if color == WHITE else WHITE


def on_board(square: Square) -> bool:
    return 0 <= square[0] < 8 and 0 <= square[1] < 8


def square_name(square: Square) -> str:
    return FILES[square[0]] + str(square[1] + 1)


@dataclass
class Move:
    start: Square
    end: Square
    piece: str
    captured: Optional[str] = None
    capture_square: Optional[Square] = None   # differs from `end` for en passant
    promotion: Optional[str] = None           # 'Q', 'R', 'B' or 'N'
    rook_start: Optional[Square] = None       # set for castling
    rook_end: Optional[Square] = None
    en_passant: bool = False

    def __str__(self) -> str:
        text = square_name(self.start) + square_name(self.end)
        return text + (self.promotion.lower() if self.promotion else "")


class ChessGame:
    START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

    def __init__(self, fen: str = START_FEN):
        self.load_fen(fen)

    # ------------------------------------------------------------------ setup
    def reset(self):
        self.load_fen(self.START_FEN)

    def load_fen(self, fen: str):
        """Set up any position from FEN notation."""
        parts = fen.split()
        placement = parts[0]
        self.turn = parts[1] if len(parts) > 1 else WHITE
        castling = parts[2] if len(parts) > 2 else "-"
        ep = parts[3] if len(parts) > 3 else "-"
        self.halfmove_clock = int(parts[4]) if len(parts) > 4 else 0
        self.fullmove_number = int(parts[5]) if len(parts) > 5 else 1

        self.board = {}
        for row_index, row in enumerate(placement.split("/")):
            rank, file = 7 - row_index, 0
            for ch in row:
                if ch.isdigit():
                    file += int(ch)
                else:
                    self.board[(file, rank)] = (WHITE if ch.isupper() else BLACK) + ch.upper()
                    file += 1

        self.castling = set(castling) - {"-"}
        self.en_passant = None if ep == "-" else (FILES.index(ep[0]), int(ep[1]) - 1)
        self.move_log = []
        self._history = []
        self.result = None
        self.position_counts = Counter([self._position_key()])
        self._update_result()

    # ---------------------------------------------------------------- queries
    def piece_at(self, square: Square) -> Optional[str]:
        return self.board.get(square)

    def king_square(self, color: str) -> Optional[Square]:
        for square, piece in self.board.items():
            if piece == color + "K":
                return square
        return None

    def in_check(self, color: str) -> bool:
        king = self.king_square(color)
        return king is not None and self.is_square_attacked(king, opponent(color))

    def is_square_attacked(self, square: Square, by: str) -> bool:
        f, r = square
        board = self.board
        pawn_dir = 1 if by == WHITE else -1
        for df in (-1, 1):
            if board.get((f + df, r - pawn_dir)) == by + "P":
                return True
        for df, dr in KNIGHT_STEPS:
            if board.get((f + df, r + dr)) == by + "N":
                return True
        for df, dr in KING_STEPS:
            if board.get((f + df, r + dr)) == by + "K":
                return True
        for directions, attackers in ((ROOK_DIRECTIONS, ("R", "Q")), (BISHOP_DIRECTIONS, ("B", "Q"))):
            for df, dr in directions:
                t = (f + df, r + dr)
                while on_board(t):
                    piece = board.get(t)
                    if piece:
                        if piece[0] == by and piece[1] in attackers:
                            return True
                        break
                    t = (t[0] + df, t[1] + dr)
        return False

    def legal_moves_from(self, square: Square) -> list:
        """Legal moves for the piece on `square` (empty if it is not that side's turn)."""
        piece = self.board.get(square)
        if not piece or piece[0] != self.turn or self.result:
            return []
        color = piece[0]
        legal = []
        for move in self._pseudo_moves(square):
            self._push(move)
            if not self.in_check(color):
                legal.append(move)
            self._pop()
        return legal

    def legal_moves(self) -> list:
        moves = []
        for square, piece in list(self.board.items()):
            if piece[0] == self.turn:
                moves.extend(self.legal_moves_from(square))
        return moves

    def has_legal_moves(self) -> bool:
        for square, piece in list(self.board.items()):
            if piece[0] == self.turn:
                color = piece[0]
                for move in self._pseudo_moves(square):
                    self._push(move)
                    safe = not self.in_check(color)
                    self._pop()
                    if safe:
                        return True
        return False

    def status_text(self) -> str:
        if self.result:
            return self.result
        side = "White" if self.turn == WHITE else "Black"
        return f"{side} to move" + ("  -  CHECK!" if self.in_check(self.turn) else "")

    # ---------------------------------------------------------------- playing
    def move(self, start: Square, end: Square, promotion: str = "Q") -> Optional[Move]:
        """Play a move if it is legal. Returns the Move, or None if illegal."""
        if self.result:
            return None
        for move in self.legal_moves_from(start):
            if move.end == end and (move.promotion is None or move.promotion == promotion.upper()):
                self._push(move)
                self.move_log.append(move)
                self.position_counts[self._position_key()] += 1
                self._update_result()
                return move
        return None

    def undo(self) -> Optional[Move]:
        if not self.move_log:
            return None
        self.position_counts[self._position_key()] -= 1
        self._pop()
        return self.move_log.pop()

    # --------------------------------------------------------------- internal
    def _can_capture(self, mover: str, target: str) -> bool:
        """May `mover` capture `target`? Standard chess: only enemy pieces."""
        return target[0] != mover[0]

    def _pseudo_moves(self, square: Square) -> list:
        """Moves that follow each piece's movement rules, ignoring check."""
        piece = self.board.get(square)
        if not piece:
            return []
        color, kind = piece[0], piece[1]
        f, r = square
        board = self.board
        moves = []

        if kind == "P":
            d = 1 if color == WHITE else -1
            start_rank, last_rank = (1, 7) if color == WHITE else (6, 0)

            def add(end, captured=None, capture_square=None, ep=False):
                if end[1] == last_rank:
                    for p in PROMOTION_PIECES:
                        moves.append(Move(square, end, piece, captured, capture_square, promotion=p))
                else:
                    moves.append(Move(square, end, piece, captured, capture_square, en_passant=ep))

            one = (f, r + d)
            if on_board(one) and one not in board:
                add(one)
                two = (f, r + 2 * d)
                if r == start_rank and two not in board:
                    add(two)
            for df in (-1, 1):
                t = (f + df, r + d)
                if not on_board(t):
                    continue
                target = board.get(t)
                if target and self._can_capture(piece, target):
                    add(t, target, t)
                elif target is None and t == self.en_passant:
                    cap = (f + df, r)
                    if board.get(cap) == opponent(color) + "P":
                        add(t, board[cap], cap, ep=True)

        elif kind in ("N", "K"):
            for df, dr in (KNIGHT_STEPS if kind == "N" else KING_STEPS):
                t = (f + df, r + dr)
                if on_board(t):
                    target = board.get(t)
                    if target is None or self._can_capture(piece, target):
                        moves.append(Move(square, t, piece, target, t if target else None))
            if kind == "K":
                moves.extend(self._castling_moves(square, color))

        else:
            directions = {"R": ROOK_DIRECTIONS, "B": BISHOP_DIRECTIONS,
                          "Q": ROOK_DIRECTIONS + BISHOP_DIRECTIONS}[kind]
            for df, dr in directions:
                t = (f + df, r + dr)
                while on_board(t):
                    target = board.get(t)
                    if target is None:
                        moves.append(Move(square, t, piece))
                    else:
                        if self._can_capture(piece, target):
                            moves.append(Move(square, t, piece, target, t))
                        break
                    t = (t[0] + df, t[1] + dr)
        return moves

    def _castling_moves(self, square: Square, color: str) -> list:
        home = 0 if color == WHITE else 7
        if square != (4, home) or self.in_check(color):
            return []
        enemy = opponent(color)
        king_right, queen_right = ("K", "Q") if color == WHITE else ("k", "q")
        board = self.board
        moves = []
        if (king_right in self.castling and board.get((7, home)) == color + "R"
                and all((x, home) not in board for x in (5, 6))
                and not any(self.is_square_attacked((x, home), enemy) for x in (5, 6))):
            moves.append(Move(square, (6, home), color + "K", rook_start=(7, home), rook_end=(5, home)))
        if (queen_right in self.castling and board.get((0, home)) == color + "R"
                and all((x, home) not in board for x in (1, 2, 3))
                and not any(self.is_square_attacked((x, home), enemy) for x in (2, 3))):
            moves.append(Move(square, (2, home), color + "K", rook_start=(0, home), rook_end=(3, home)))
        return moves

    def _push(self, move: Move):
        self._history.append((dict(self.board), set(self.castling), self.en_passant, self.turn,
                              self.halfmove_clock, self.fullmove_number, self.result))
        board = self.board
        color = move.piece[0]
        del board[move.start]
        if move.capture_square is not None:
            board.pop(move.capture_square, None)
        board[move.end] = color + move.promotion if move.promotion else move.piece
        if move.rook_start is not None:
            board[move.rook_end] = board.pop(move.rook_start)

        if move.piece[1] == "K":
            self.castling -= {"K", "Q"} if color == WHITE else {"k", "q"}
        for s in (move.start, move.end):
            if s in CASTLING_CORNERS:
                self.castling.discard(CASTLING_CORNERS[s])

        is_pawn = move.piece[1] == "P"
        if is_pawn and abs(move.end[1] - move.start[1]) == 2:
            self.en_passant = (move.start[0], (move.start[1] + move.end[1]) // 2)
        else:
            self.en_passant = None
        self.halfmove_clock = 0 if (is_pawn or move.captured) else self.halfmove_clock + 1
        if self.turn == BLACK:
            self.fullmove_number += 1
        self.turn = opponent(self.turn)

    def _pop(self):
        (self.board, self.castling, self.en_passant, self.turn,
         self.halfmove_clock, self.fullmove_number, self.result) = self._history.pop()

    def _position_key(self):
        return (frozenset(self.board.items()), self.turn, frozenset(self.castling), self.en_passant)

    def _insufficient_material(self) -> bool:
        others = [(sq, p) for sq, p in self.board.items() if p[1] != "K"]
        if not others:
            return True
        if len(others) == 1 and others[0][1][1] in "NB":
            return True
        if all(p[1] == "B" for _, p in others):
            return len({(sq[0] + sq[1]) % 2 for sq, _ in others}) == 1
        return False

    def _update_result(self):
        if not self.has_legal_moves():
            if self.in_check(self.turn):
                winner = "White" if self.turn == BLACK else "Black"
                self.result = f"Checkmate - {winner} wins"
            else:
                self.result = "Stalemate - draw"
        elif self.halfmove_clock >= 100:
            self.result = "Draw by fifty-move rule"
        elif self.position_counts[self._position_key()] >= 3:
            self.result = "Draw by threefold repetition"
        elif self._insufficient_material():
            self.result = "Draw by insufficient material"
        else:
            self.result = None
