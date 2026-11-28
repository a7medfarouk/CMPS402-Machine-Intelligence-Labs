"""Score nonterminal positions from a fixed MAX perspective."""
from game_lab.games import ConnectFour, Chomp, State

def evaluate_connect_four(game: ConnectFour, state: State, max_player: int):
    """Use Connect Four features to return a finite score between -1000 and 1000."""
    score = 0
    opponent = 1 - max_player

    for line in game.lines:
        cells = [state.board[r][c] for r, c in line]

        for player, sign in ((max_player, 1), (opponent, -1)):
            count = cells.count(player)

            if cells.count(1 - player) == 0:
                if count == 3:
                    empty = next((r, c) for r, c in line
                                 if state.board[r][c] is None)
                    r, c = empty
                    playable = r == 5 or state.board[r + 1][c] is not None
                    score += sign * (50 if playable else 5)
                elif count == 2:
                    score += sign * 10
                elif count == 1:
                    score += sign * 2

    return max(-1000, min(1000, score))

def evaluate_chomp(game: Chomp, state: State, max_player: int):
    """Use the bar shape and side to move to score Chomp."""
    # state.board holds one remaining length per row (three or four rows).
    # Each action is a (row, column) pair. game.get_turn(state) identifies who moves next.
    direction = 1 if game.get_turn(state) == max_player else -1
    lengths = [x for x in state.board if x > 0]

    # A strip is favorable to the player whose turn it is.
    if len(lengths) == 1:
        return direction * 100

    # A square is better than a corner.
    if len(lengths) >= 2 and len(set(lengths)) == 1:
        return direction * 50

    # Prefer positions with more safe moves.
    safe_moves = sum(
        not game.is_terminal(game.get_successor(state, action))[0]
        for action in game.get_actions(state)
    )

    return direction * (10 + safe_moves)
