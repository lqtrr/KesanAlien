"""Small, asset-free form identifiers. Audio follows the game's mixer lifecycle."""
from functools import lru_cache

import numpy as np
import pygame


# Rim color, two notes in Hz, polygon points relative to the badge center.
_CUES = {
    'human': ((90, 210, 120), (523, 392),
              [(-6, -5), (6, -5), (5, 2), (0, 7), (-5, 2)]),
    'swampfire': ((255, 140, 40), (330, 523),
                  [(-6, 1), (-4, -4), (-2, 0), (1, -7), (6, 1), (3, 6), (-3, 6)]),
    'humungousaur': ((240, 120, 60), (220, 147),
                     [(-6, -3), (-3, -6), (3, -6), (6, -3), (6, 5), (-6, 5)]),
    'bigchill': ((150, 220, 255), (659, 988),
                 [(0, -7), (5, 0), (0, 7), (-5, 0)]),
    'feedback': ((255, 240, 80), (494, 740),
                 [(1, -7), (-6, 1), (-1, 1), (-3, 7), (6, -1), (1, -1), (4, -7)]),
    'waybig': ((235, 235, 255), (196, 392),
               [(0, -7), (7, 1), (3, 1), (3, 6), (-3, 6), (-3, 1), (-7, 1)]),
    'alienx': ((255, 60, 90), (784, 466),
               [(0, -8), (2, -2), (8, 0), (2, 2), (0, 8), (-2, 2), (-8, 0), (-2, -2)]),
}


def draw_badge(surface, form, center):
    """Draw a radius-11 badge in screen coordinates."""
    color, _, points = _CUES.get(form, _CUES['human'])
    x, y = map(round, center)
    pygame.draw.circle(surface, (12, 19, 36), (x, y), 11)
    pygame.draw.circle(surface, color, (x, y), 11, 2)
    pygame.draw.polygon(surface, color, [(x + dx, y + dy) for dx, dy in points])


@lru_cache(maxsize=14)
def _sound(form, rate, channels):
    # Fade both ends of each 90 ms note to prevent clicks.
    t = np.arange(round(rate * .09)) / rate
    envelope = np.minimum(1, t / .005) * np.maximum(0, 1 - t / .09) ** 2
    samples = np.concatenate([np.sin(2 * np.pi * hz * t) * envelope
                              for hz in _CUES[form][1]])
    pcm = (samples * 5500).astype(np.int16)
    if channels > 1:
        pcm = np.repeat(pcm[:, None], channels, axis=1)
    return pygame.sndarray.make_sound(pcm)


def play_form(form):
    """Play once on form entry. Return None if audio is unavailable."""
    try:
        config = pygame.mixer.get_init()
        if config and config[1] == -16 and form in _CUES:
            sound = _sound(form, config[0], config[2])
            # Explicit channels avoid SDL retaining an out-of-range reservation after mixer restart.
            count = pygame.mixer.get_num_channels()
            for index in range(17 if count >= 21 else 0, count):
                channel = pygame.mixer.Channel(index)
                if not channel.get_busy():
                    channel.play(sound)
                    return channel
    except (pygame.error, NotImplementedError):
        # Pygame can run with no audio device or without its mixer module.
        return None
