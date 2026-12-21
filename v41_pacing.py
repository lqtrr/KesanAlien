"""Campaign-only damage pacing. Base attacks, cooldowns and ranges stay intact."""

_NORMAL = {'easy': .75, 'normal': .70, 'hard': .65}
_QUEEN = {'easy': .78, 'normal': .74, 'hard': .70}
_INCOMING = {'easy': .60, 'normal': .80, 'hard': 1.15}


def outgoing_damage(amount, difficulty, kind, raider=False):
    """Scale each raw hit once, before freeze, armour and other statuses.

    Repair waves are timed. The encounter's shield absorbs an entire raider
    via a single hit for its current HP + 1 (at most 6 for a fresh raider).
    Keeping 90% preserves that counter and still slows continuous fire.
    """
    factors = _QUEEN if kind == 'boss' else _NORMAL
    scale = .90 if raider else factors.get(difficulty, factors['normal'])
    return max(0., float(amount)) * scale


def incoming_damage(amount, difficulty):
    """Scale damage received without changing enemy attack timing or tells."""
    return max(0., float(amount)) * _INCOMING.get(difficulty, _INCOMING['normal'])

