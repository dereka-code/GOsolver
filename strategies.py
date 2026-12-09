# =========================================================
# Reward weights for each strategy.
#
# Change numbers here, never in reward.py.
#   - "weight":  multiplied by the rule's raw value
#   - "enabled": False turns a rule off without deleting it
#   - any other keys are extra settings passed to that rule
# Rules left out of a strategy are simply off.
#
# To add a strategy: copy a block below and give it a new name.
# To add a rule: write it in reward.py with @rule("name"), then
# give it an entry here.
# =========================================================

STRATEGIES = {
    "aggressive": {
        # Reward returned for an illegal move. -inf means a solver
        # that picks the highest reward can never choose one.
        "illegal_move": float("-inf"),
        "rules": {
            # raw value: 1.0 at the center (4,4), falling to 0.0 at the corners
            "center":             {"enabled": True,  "weight": 10},
            # raw value: number of stones captured. Largest reward.
            "capture":            {"enabled": True,  "weight": 100},
            # raw value: 1 if the move takes a liberty from an enemy group
            # while touching one of my own stones. Ranked below a capture.
            "liberty_connection": {"enabled": True,  "weight": 60},
            # raw value: 1 if the move gives its group two eyes
            # (and none of the groups it joined had two eyes before)
            "two_eyes":           {"enabled": True,  "weight": 30},
            # raw value: 1 on the four corner points
            "corner":             {"enabled": True,  "weight": -50},
            # raw value: 1 on edge points. include_corners=False means
            # corners get only the corner penalty, not both.
            "edge":               {"enabled": True,  "weight": -20, "include_corners": False},
            # Final win/loss hook: +1 if `color` wins, -1 if it loses.
            # Only fires on the move that ends the game (the second pass).
            "terminal":           {"enabled": False, "weight": 1000},
        },
    },
    "passive": {
            # Reward returned for an illegal move. -inf means a solver
            # that picks the highest reward can never choose one.
            "illegal_move": float("-inf"),
            "rules": {
                # raw value: 1.0 at the center (4,4), falling to 0.0 at the corners
                "center":             {"enabled": True,  "weight": 10},
                # raw value: number of stones captured. Largest reward.
                "capture":            {"enabled": True,  "weight": 50},
                # raw value: 1 if the move takes a liberty from an enemy group
                # while touching one of my own stones. Ranked below a capture.
                "liberty_connection": {"enabled": True,  "weight": 60},
                # raw value: 1 if the move gives its group two eyes
                # (and none of the groups it joined had two eyes before)
                "two_eyes":           {"enabled": True,  "weight": 100},
                # raw value: 1 on the four corner points
                "corner":             {"enabled": True,  "weight": -50},
                # raw value: 1 on edge points. include_corners=False means
                # corners get only the corner penalty, not both.
                "edge":               {"enabled": True,  "weight": -20, "include_corners": False},
                # Final win/loss hook: +1 if `color` wins, -1 if it loses.
                # Only fires on the move that ends the game (the second pass).
                "terminal":           {"enabled": False, "weight": 1000},
            },
        },

    # Round 1: "aggressive" plus rules that check whether a stone can
    # survive. Each new weight targets a number in
    # reports/2026-12-09-baseline/ANALYSIS.md.
    "tactical": {
        "illegal_move": float("-inf"),
        "rules": {
            # center pull only in the opening (first 12 moves)
            "center":             {"enabled": True,  "weight": 10, "until_move": 12},
            "capture":            {"enabled": True,  "weight": 100},
            "liberty_connection": {"enabled": True,  "weight": 60},
            # life is now worth more than contact (was 30 in aggressive)
            "two_eyes":           {"enabled": True,  "weight": 100},
            "corner":             {"enabled": True,  "weight": -50},
            "edge":               {"enabled": True,  "weight": -20, "include_corners": False},
            "terminal":           {"enabled": False, "weight": 1000},
            # raw value: 1 if my new group has 1 liberty and I captured nothing
            "self_atari":         {"enabled": True,  "weight": -120},
            # raw value: 1 if I start a liberty race I'll lose, or replay a
            # point where my stones already died and the enemy surrounds it
            "losing_fight":       {"enabled": True,  "weight": -80},
            # raw value: 1 if the opponent could make two eyes by playing here
            "block_eye":          {"enabled": True,  "weight": 90},
            # raw value: 1 if no friend within 2 steps and 2+ enemies are
            "lone_stone":         {"enabled": True,  "weight": -40},
            # raw value: number of enemy groups I put in atari
            "atari_enemy":        {"enabled": True,  "weight": 40},
            # raw value: liberties of my new group, capped at 4
            "own_liberties":      {"enabled": True,  "weight": 5, "cap": 4},
        },
    },
}
