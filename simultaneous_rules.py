"""Simultaneous chess: both players pick a move, then both moves happen at once.

Built on top of the standard rules in chess_rules.py (pieces move the same way).

Rules of this variant
  * Each turn, White and Black each choose one move from the CURRENT position.
    When both have chosen, the two moves are carried out at the same time.
  * There is no check or checkmate. A king may move onto an attacked square.
    You win by capturing the enemy king.
  * You may capture your OWN pieces too (any piece except your own king).
  * If a white and a black piece land on the same square, BOTH are lost -
    except in these cases (checked in this order):
      1. The square already had a piece on it that stayed put: that piece is
         captured, and the mover of the SAME colour as that piece survives,
         even if the other mover is a king.
         (White pawn on a square, white rook and black rook both move there:
         the pawn is gone and the white rook stays.)
      2. Otherwise, if the two kings collide: the game is a draw.
      3. Otherwise, a king that collides with any other piece survives.
  * If you move onto a square whose enemy piece moves away that same turn,
    you just land there - the enemy piece dodged and is not captured.
    (This includes two pieces that "swap" squares: both survive.)
  * Pieces only need a clear path in the position at the start of the turn.
  * Castling: king and rook must not have moved and the squares between them
    must be empty; being attacked does not matter. If the enemy lands on the
    rook's or king's castling square, the pieces that collide are lost.
  * En passant: works as normal against a pawn that double-stepped last turn,
    unless that pawn moves away this turn (then the capture misses).
  * If a side has no possible move, it passes.
  * The game ends when a king is captured. If both kings are lost on the same
    turn, it is a draw. Also a draw: only the two kings left, neither side able
    to move, or 50 turns in a row with no capture and no pawn move.
"""
from dataclasses import dataclass, field
from typing import Optional

from chess_rules import BLACK, WHITE, ChessGame, Move, opponent

FIFTY_TURN_LIMIT = 50


@dataclass
class TurnResult:
    """What happened in one turn, so the 3D board can animate it."""
    moves: dict                                    # side -> Move or None (passed)
    movements: list = field(default_factory=list)  # (side, start, end, code, survived)
    captured: list = field(default_factory=list)   # (square, code) taken while standing still
    collisions: list = field(default_factory=list) # squares where two pieces landed and died


class SimultaneousGame(ChessGame):
    # ------------------------------------------------------------------ setup
    def load_fen(self, fen: str):
        self.ep_for = {WHITE: None, BLACK: None}
        self.last_turn = None
        self.kings_collided = False
        super().load_fen(fen)
        if self.en_passant:
            self.ep_for[self.turn] = self.en_passant
        self.turn_number = 1

    # ---------------------------------------------------------------- queries
    def legal_moves_from(self, square) -> list:
        """Every move the piece on `square` may choose this turn (no check rule)."""
        piece = self.board.get(square)
        if not piece or self.result:
            return []
        self.en_passant = self.ep_for[piece[0]]
        return self._pseudo_moves(square)

    def has_moves(self, side: str) -> bool:
        return any(self.legal_moves_from(sq) for sq, p in list(self.board.items()) if p[0] == side)

    def _can_capture(self, mover: str, target: str) -> bool:
        """Any piece may be captured, by either side - except your own king."""
        return not (target[0] == mover[0] and target[1] == "K")

    def king_in_danger(self, side: str) -> bool:
        """True if the king could be captured by the opponent this turn."""
        return self.in_check(side)

    def status_text(self) -> str:
        return self.result or f"Turn {self.turn_number}"

    # ---------------------------------------------------------------- playing
    def play_turn(self, white_move: Optional[Move], black_move: Optional[Move]) -> TurnResult:
        """Carry out both chosen moves at once. Use None for a side that passes."""
        self._history.append((dict(self.board), set(self.castling), dict(self.ep_for),
                              self.halfmove_clock, self.turn_number, self.result, self.last_turn))
        moves = {WHITE: white_move, BLACK: black_move}
        turn = TurnResult(moves=moves)
        board = self.board

        # 1. Every moving piece leaves its starting square.
        landings = {WHITE: {}, BLACK: {}}
        for side, m in moves.items():
            if m is None:
                continue
            board.pop(m.start, None)
            code = side + m.promotion if m.promotion else m.piece
            landings[side][m.end] = (m.start, code)
            if m.rook_start is not None:
                board.pop(m.rook_start, None)
                landings[side][m.rook_end] = (m.rook_start, side + "R")

        # 2. Captures hit any piece (either colour) that is still standing there.
        occupied = {}   # destination square -> the piece that was standing on it
        for side, m in moves.items():
            if m is None or m.capture_square is None:
                continue
            target = board.get(m.capture_square)
            if target:
                del board[m.capture_square]
                turn.captured.append((m.capture_square, target))
                occupied[m.capture_square] = target

        # 3. White and black landing on the same square: decide who survives.
        collisions = set(landings[WHITE]) & set(landings[BLACK])
        turn.collisions = sorted(collisions)
        self.kings_collided = False
        winners = {}    # collision square -> surviving side (None = both lost)
        for end in collisions:
            white_king = landings[WHITE][end][1][1] == "K"
            black_king = landings[BLACK][end][1][1] == "K"
            if end in occupied:
                winners[end] = occupied[end][0]   # same colour as the piece that was there
            elif white_king and black_king:
                self.kings_collided = True
                winners[end] = None
            elif white_king:
                winners[end] = WHITE
            elif black_king:
                winners[end] = BLACK
            else:
                winners[end] = None
        for side in (WHITE, BLACK):
            for end, (start, code) in landings[side].items():
                survived = end not in collisions or winners[end] == side
                if survived:
                    board[end] = code
                turn.movements.append((side, start, end, code, survived))

        # 4. Bookkeeping for next turn.
        self._update_castling_rights()
        self.ep_for = {WHITE: None, BLACK: None}
        for side, m in moves.items():
            if (m and m.piece[1] == "P" and abs(m.end[1] - m.start[1]) == 2
                    and board.get(m.end) == m.piece):
                self.ep_for[opponent(side)] = (m.start[0], (m.start[1] + m.end[1]) // 2)

        pawn_moved = any(m and m.piece[1] == "P" for m in moves.values())
        if pawn_moved or turn.captured or turn.collisions:
            self.halfmove_clock = 0
        else:
            self.halfmove_clock += 1
        self.turn_number += 1
        self.last_turn = turn
        self._update_result()
        return turn

    def undo(self):
        """Take back the whole last turn (both players' moves)."""
        if not self._history:
            return None
        (self.board, self.castling, self.ep_for, self.halfmove_clock,
         self.turn_number, self.result, self.last_turn) = self._history.pop()
        return True

    # --------------------------------------------------------------- internal
    def _castling_moves(self, square, color):
        """Castling without the 'not through check' conditions."""
        home = 0 if color == WHITE else 7
        if square != (4, home):
            return []
        king_right, queen_right = ("K", "Q") if color == WHITE else ("k", "q")
        board = self.board
        moves = []
        if (king_right in self.castling and board.get((7, home)) == color + "R"
                and all((x, home) not in board for x in (5, 6))):
            moves.append(Move(square, (6, home), color + "K", rook_start=(7, home), rook_end=(5, home)))
        if (queen_right in self.castling and board.get((0, home)) == color + "R"
                and all((x, home) not in board for x in (1, 2, 3))):
            moves.append(Move(square, (2, home), color + "K", rook_start=(0, home), rook_end=(3, home)))
        return moves

    def _update_castling_rights(self):
        """A right survives only while that king and rook are still on their home squares."""
        homes = {"K": ((4, 0), (7, 0), WHITE), "Q": ((4, 0), (0, 0), WHITE),
                 "k": ((4, 7), (7, 7), BLACK), "q": ((4, 7), (0, 7), BLACK)}
        for right, (king_sq, rook_sq, side) in homes.items():
            if self.board.get(king_sq) != side + "K" or self.board.get(rook_sq) != side + "R":
                self.castling.discard(right)

    def _update_result(self):
        kings = {side: self.king_square(side) is not None for side in (WHITE, BLACK)}
        if getattr(self, "kings_collided", False):
            self.result = "The kings collided - draw"
        elif not kings[WHITE] and not kings[BLACK]:
            self.result = "Both kings lost - draw"
        elif not kings[WHITE]:
            self.result = "Black wins - White's king was taken"
        elif not kings[BLACK]:
            self.result = "White wins - Black's king was taken"
        elif all(p[1] == "K" for p in self.board.values()):
            self.result = "Only kings left - draw"
        elif self.halfmove_clock >= FIFTY_TURN_LIMIT:
            self.result = f"Draw - {FIFTY_TURN_LIMIT} turns without a capture or pawn move"
        else:
            self.result = None
            if not self.has_moves(WHITE) and not self.has_moves(BLACK):
                self.result = "Neither side can move - draw"
