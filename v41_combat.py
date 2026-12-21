"""Ke San Alien V4.1 - Two-Phase Event-Synced Combat, 35 Skills & Enemy/Boss AI.

Owned by Team G (G2-01..G2-03, G3-01..G3-03).
Driven by assets/alien_v4/code/alien_v4.py Animation.advance(dt) so every attack
locks (form, action, face, aim) on acceptance and executes damage/projectiles
EXACTLY ONCE at event_frame, cancelling cleanly on stun/freeze/death/form-change/pause.
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Import alien_v4 adapter without requiring a pygame display
_ALIEN_V4_CODE = Path(__file__).resolve().parent / "assets" / "alien_v4" / "code"
if str(_ALIEN_V4_CODE) not in sys.path:
    sys.path.insert(0, str(_ALIEN_V4_CODE))

import alien_v4  # noqa: E402
from alien_v4 import ACTIONS, CLIPS, RULES, WORLD, Animation  # noqa: E402

FORMS = RULES["FORMS"]
ABIL = RULES["ABIL"]
GUARD_MODES = RULES["GUARD"]
PRIMARY = RULES["PRIMARY"]
MELEE = RULES["MELEE"]
ESPEC = RULES["ESPEC"]

LEVEL_W = float(WORLD.get("LEVEL_W", 5500))
GROUND_Y = float(WORLD.get("GROUND_Y", 440))
ARENA_L = float(WORLD.get("ARENA_L", 4560))
BOSS_X = float(WORLD.get("BOSS_X", 4620))
JAMMER_X = 4720.0
JAMMER_RANGE = 110.0
JAMMER_STUN_DUR = 4.0
JAMMER_COOLDOWN = 14.0

DASH_KIND: dict[str, str] = {
    "human": "evade",
    "swampfire": "wave",
    "humungousaur": "ram",
    "bigchill": "evade",
    "feedback": "zap",
    "waybig": "sweep",
    "alienx": "blink",
}

FEEDBACK_SPECIAL_CHARGE_COST = 20.0
FEEDBACK_ZAP_CHARGE_COST = 10.0


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


@dataclass(frozen=True)
class SkillSpec:
    form: str
    action: str
    name_vn: str
    cd: float
    energy_cost: float = 0.0
    charge_cost: float = 0.0
    dash_kind: str | None = None
    clip_key: str = ""
    fx_key: str = ""


def _build_skill_table() -> dict[tuple[str, str], SkillSpec]:
    table: dict[tuple[str, str], SkillSpec] = {}
    special_cds = {
        "human": 6.0,
        "swampfire": 3.5,
        "humungousaur": 9.0,
        "bigchill": 5.0,
        "feedback": 2.0,
        "waybig": 7.0,
        "alienx": 10.0,
    }
    dash_cds = {
        "human": 1.2,
        "swampfire": 2.0,
        "humungousaur": 1.4,
        "bigchill": 1.2,
        "feedback": 1.2,
        "waybig": 2.0,
        "alienx": 1.2,
    }
    for form in FORMS:
        names = ABIL[form]
        for idx, action in enumerate(ACTIONS):
            if action == "shoot":
                cd = float(PRIMARY[form]["cd"])
            elif action == "melee":
                cd = float(MELEE[form][2])
            elif action == "guard":
                cd = 0.0
            elif action == "special":
                cd = special_cds[form]
            else:
                cd = dash_cds[form]

            charge_cost = 0.0
            if form == "feedback" and action == "special":
                charge_cost = FEEDBACK_SPECIAL_CHARGE_COST
            elif form == "feedback" and action == "dash":
                charge_cost = FEEDBACK_ZAP_CHARGE_COST

            table[(form, action)] = SkillSpec(
                form=form,
                action=action,
                name_vn=names[idx],
                cd=cd,
                energy_cost=0.0,
                charge_cost=charge_cost,
                dash_kind=DASH_KIND[form] if action == "dash" else None,
                clip_key=f"{form}/{action}",
                fx_key=f"fx/{form}_{action}",
            )
    return table


SKILL_TABLE: dict[tuple[str, str], SkillSpec] = _build_skill_table()


@dataclass
class RectBox:
    """Lightweight AABB so combat logic runs identically with or without pygame."""

    x: float
    y: float
    w: float
    h: float

    @property
    def left(self) -> float:
        return self.x

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def top(self) -> float:
        return self.y

    @property
    def bottom(self) -> float:
        return self.y + self.h

    @property
    def centerx(self) -> float:
        return self.x + self.w * 0.5

    @property
    def centery(self) -> float:
        return self.y + self.h * 0.5

    def colliderect(self, other: Any) -> bool:
        return (
            self.left < other.right
            and self.right > other.left
            and self.top < other.bottom
            and self.bottom > other.top
        )

    def collidepoint(self, px: float, py: float) -> bool:
        return self.left <= px <= self.right and self.top <= py <= self.bottom

    def union(self, other: RectBox) -> RectBox:
        l = min(self.left, other.left)
        t = min(self.top, other.top)
        r = max(self.right, other.right)
        b = max(self.bottom, other.bottom)
        return RectBox(l, t, r - l, b - t)

    def inflate(self, dw: float, dh: float) -> RectBox:
        return RectBox(self.x - dw * 0.5, self.y - dh * 0.5, self.w + dw, self.h + dh)


@dataclass
class PendingAction:
    form: str
    action: str
    face: int
    aim: tuple[float, float]
    dash_kind: str | None = None
    charge_snapshot: float = 0.0
    executed: bool = False


@dataclass
class Projectile:
    x: float
    y: float
    vx: float
    vy: float
    dmg: float
    r: float
    col: tuple[int, int, int]
    life: float = 1.4
    owner: str = "player"
    form: str = "human"
    pierce: bool = False
    grav: float = 0.0
    burn: bool = False
    freeze: float = 0.0
    chain: bool = False
    heavy: bool = False
    hit_ids: set[int] = field(default_factory=set)


@dataclass
class PlayerActor:
    x: float = 120.0
    y: float = GROUND_Y
    vx: float = 0.0
    vy: float = 0.0
    face: int = 1
    aim: tuple[float, float] = (1.0, 0.0)
    on_ground: bool = True
    hp: float = 100.0
    max_hp: float = 100.0
    energy: float = 0.0
    form: str = "human"
    form_t: float = 0.0
    inv: float = 0.0
    stun: float = 0.0
    freeze: float = 0.0
    charge: float = 0.0
    rampage: float = 0.0
    guard: str | None = None
    guard_left: float = 2.5
    guard_lock: bool = False
    dash_t: float = 0.0
    dash_kind: str | None = None
    dash_hit: set[int] = field(default_factory=set)
    cd: dict[str, float] = field(default_factory=lambda: {"shoot": 0.0, "melee": 0.0, "special": 0.0, "dash": 0.0})
    anim: Animation = field(default_factory=lambda: Animation("human/idle"))
    pending: PendingAction | None = None

    @property
    def size(self) -> tuple[int, int]:
        w, h = FORMS[self.form]["size"]
        k = 1.4 if self.rampage > 0 else 1.0
        return int(w * k), int(h * k)

    @property
    def alive(self) -> bool:
        return self.hp > 0

    def rect(self) -> RectBox:
        w, h = self.size
        return RectBox(self.x - w * 0.5, self.y - h, w, h)

    def cancel_pending(self, reason: str = "") -> bool:
        """Cancel any pending attack cleanly so its event_frame never fires."""
        had = self.pending is not None
        if self.pending is not None:
            self.pending = None
        if not self.anim.spec["loop"]:
            self.anim.cancel()
        return had

    def set_form(self, new_form: str) -> None:
        if new_form not in FORMS:
            raise ValueError(f"Unknown form: {new_form}")
        self.cancel_pending("form_change")
        self.form = new_form
        self.form_t = float(FORMS[new_form]["dur"])
        self.rampage = 0.0
        self.charge = 0.0
        self.guard = None
        self.dash_t = 0.0
        self.dash_kind = None
        self.dash_hit.clear()
        self.anim.start(f"{new_form}/idle")


@dataclass
class EnemyActor:
    kind: str
    x: float
    enemy_id: str = ""
    y: float = GROUND_Y
    w: float = 34.0
    h: float = 58.0
    hp: float = 3.0
    max_hp: float = 3.0
    spd: float = 75.0
    en: float = 10.0
    col: tuple[int, int, int] = (190, 80, 200)
    face: int = -1
    state: str = "patrol"
    t: float = 0.0
    cd: float = 0.8
    freeze: float = 0.0
    stun: float = 0.0
    burn: float = 0.0
    btick: float = 0.0
    flash: float = 0.0
    pdir: int = -1
    dead: bool = False
    # Boss specific
    phase: int = 1
    sumt: float = 5.0
    lunge_cd: float = 4.0
    lunge_t: float = 0.0
    lunge_dir: int = -1
    jammer_stun: float = 0.0
    # Animation & locked pending event
    anim: Animation = field(init=False)
    pending_action: str | None = None
    pending_face: int = -1

    def __post_init__(self) -> None:
        sp = ESPEC[self.kind]
        self.w = float(sp["w"])
        self.h = float(sp["h"])
        self.hp = float(sp["hp"])
        self.max_hp = float(sp["hp"])
        self.spd = float(sp["spd"])
        self.en = float(sp["en"])
        self.col = tuple(sp["col"])
        if self.kind == "flyer":
            self.y = 200.0
        if not self.enemy_id:
            self.enemy_id = f"{self.kind}@{int(self.x)}"
        self.anim = Animation(f"{self.kind}/idle")

    @property
    def alive(self) -> bool:
        return self.hp > 0 and not self.dead

    def rect(self) -> RectBox:
        return RectBox(self.x - self.w * 0.5, self.y - self.h, self.w, self.h)

    def cancel_pending(self) -> bool:
        had = self.pending_action is not None
        self.pending_action = None
        if not self.anim.spec["loop"]:
            self.anim.cancel()
        return had


class CombatEngine:
    """Self-contained V4.1 combat & AI engine with deterministic two-phase event execution."""

    def __init__(
        self,
        player: PlayerActor | None = None,
        enemies: list[EnemyActor] | None = None,
        solids: list[RectBox] | None = None,
        story: Any | None = None,
    ):
        self.player = player or PlayerActor()
        self.enemies: list[EnemyActor] = list(enemies) if enemies is not None else []
        self.solids: list[RectBox] = list(solids) if solids is not None else []
        self.story = story
        self.player_shots: list[Projectile] = []
        self.enemy_bullets: list[Projectile] = []
        self.events: list[dict[str, Any]] = []
        self.t: float = 0.0
        self.reveal_until: float = 0.0
        self.timestop: float = 0.0
        self.victory: bool = False
        self.armor_warned: bool = False
        self.jammer_cd: float = 0.0
        self.kills: int = 0
        self.score: int = 0
        self.shake: float = 0.0

    def pop_events(self) -> list[dict[str, Any]]:
        out = list(self.events)
        self.events.clear()
        return out

    def _emit(self, event_type: str, **payload: Any) -> None:
        self.events.append({"type": event_type, "t": self.t, **payload})

    # ---- Stealth visibility & alpha ----
    def is_enemy_revealed(self, e: EnemyActor) -> bool:
        if e.kind != "stealth":
            return True
        return (
            self.t < self.reveal_until
            or abs(e.x - self.player.x) < 170.0
            or e.flash > 0
            or e.pending_action == "attack"
        )

    def enemy_alpha(self, e: EnemyActor) -> float:
        """Stealth enemies render at low unrevealed alpha (0.12) until revealed."""
        if e.kind != "stealth":
            return 1.0
        return 1.0 if self.is_enemy_revealed(e) else 0.12

    # ---- Phase 1: Command Acceptance ----
    def accept_action(self, action: str, *, face: int | None = None, aim: tuple[float, float] | None = None) -> bool:
        """Accept a player action and lock (form, action, face, aim).

        Deducts cooldown & charge cost EXACTLY ONCE on acceptance.
        Never resets an active clip before its event_frame has fired.
        """
        p = self.player
        if self.victory or not p.alive or p.stun > 0 or p.freeze > 0:
            return False
        if action not in ACTIONS:
            return False

        if action == "guard":
            # Guard is sustained rather than a one-shot event attack
            if p.dash_t > 0 or p.guard_lock or p.guard_left <= 0:
                return False
            p.guard = GUARD_MODES[p.form]
            clip = f"{p.form}/guard"
            if p.anim.key != clip or p.anim.done:
                p.anim.start(clip)
            return True

        # Never interrupt/reset an in-flight attack before its event_frame has fired!
        if p.pending is not None and not p.pending.executed and not p.anim.fired:
            return False

        if p.cd.get(action, 0.0) > 0:
            return False
        if p.dash_t > 0 and action in ("shoot", "melee"):
            return False

        spec = SKILL_TABLE[(p.form, action)]
        # Resource validation (Feedback special & zap dash require charge)
        if spec.charge_cost > 0 and p.charge < spec.charge_cost:
            self._emit("insufficient_charge", form=p.form, action=action, need=spec.charge_cost, have=p.charge)
            return False

        # Deduct cooldown & charge ONCE on acceptance
        p.cd[action] = spec.cd
        charge_snap = p.charge
        if p.form == "feedback" and action == "special":
            p.charge = 0.0
        elif spec.charge_cost > 0:
            p.charge = max(0.0, p.charge - spec.charge_cost)

        locked_face = p.face if face is None else (1 if face >= 0 else -1)
        locked_aim = p.aim if aim is None else aim
        if locked_aim[0] == 0 and locked_aim[1] == 0:
            locked_aim = (float(locked_face), 0.0)

        p.pending = PendingAction(
            form=p.form,
            action=action,
            face=locked_face,
            aim=locked_aim,
            dash_kind=spec.dash_kind,
            charge_snapshot=charge_snap,
            executed=False,
        )
        # For Way Big continuous fast fire, pace clip duration cleanly so event_frame=3 hits right at cd
        dur = None
        if p.form == "waybig" and action == "shoot":
            dur = max(0.18, spec.cd * 2.0)
        p.anim.start(spec.clip_key, duration=dur)
        self._emit("action_accepted", form=p.form, action=action, face=locked_face, aim=locked_aim, fx=spec.fx_key)
        return True

    def release_guard(self) -> None:
        self.player.guard = None

    def interrupt_player(self, *, stun: float = 0.0, freeze: float = 0.0, reason: str = "stun") -> None:
        """Stun or freeze the player, cancelling any pending action before event_frame."""
        p = self.player
        if stun > 0:
            p.stun = max(p.stun, stun)
        if freeze > 0:
            p.freeze = max(p.freeze, freeze)
        if p.cancel_pending(reason):
            self._emit("action_cancelled", reason=reason, form=p.form)
        p.guard = None

    def change_player_form(self, new_form: str) -> None:
        old_form = self.player.form
        had_pending = self.player.pending is not None
        self.player.set_form(new_form)
        if had_pending:
            self._emit("action_cancelled", reason="form_change", form=old_form)
        self._emit("form_changed", old_form=old_form, new_form=new_form)

    # ---- Phase 2: Execution at Animation event_frame ----
    def _execute_pending_player_action(self, ev: str) -> None:
        p = self.player
        pend = p.pending
        if pend is None or pend.executed or self.victory or not p.alive:
            return
        pend.executed = True
        form, action, face, aim = pend.form, pend.action, pend.face, pend.aim

        if action == "shoot":
            sp = PRIMARY[form]
            w, h = p.size
            ox = p.x + aim[0] * (w * 0.5 + 10.0)
            oy = p.y - h * 0.62 + aim[1] * 12.0
            proj = Projectile(
                x=ox,
                y=oy,
                vx=aim[0] * sp["speed"],
                vy=aim[1] * sp["speed"],
                dmg=float(sp["dmg"]),
                r=float(sp["r"]),
                col=tuple(sp["col"]),
                life=1.4,
                owner="player",
                form=form,
                pierce=bool(sp.get("pierce", False)),
                grav=float(sp.get("grav", 0.0)),
                burn=bool(sp.get("burn", False)),
                freeze=float(sp.get("freeze", 0.0)),
                chain=bool(sp.get("chain", False)),
                heavy=bool(sp.get("heavy", False)),
            )
            self.player_shots.append(proj)
            self._emit("skill_executed", form=form, action="shoot", event=ev)

        elif action == "melee":
            reach, dmg, _cd, sh, heavy, burn, freeze, shock = MELEE[form]
            actual_dmg = float(dmg) * (1.5 if p.rampage > 0 else 1.0)
            self._execute_melee_box(
                reach=float(reach),
                dmg=actual_dmg,
                face=face,
                shake=float(sh),
                heavy=bool(heavy),
                burn=bool(burn),
                freeze=float(freeze),
                chain=bool(shock),
            )
            self._emit("skill_executed", form=form, action="melee", event=ev)

        elif action == "special":
            self._execute_special(pend)
            self._emit("skill_executed", form=form, action="special", event=ev)

        elif action == "dash":
            self._execute_dash(pend)
            self._emit("skill_executed", form=form, action="dash", dash_kind=pend.dash_kind, event=ev)

    def _melee_box(self, reach: float, face: int) -> RectBox:
        p = self.player
        w, h = p.size
        x0 = p.x - (w * 0.5 if face > 0 else reach)
        return RectBox(x0, p.y - h * 1.1, reach + w * 0.5, h * 1.2)

    def _execute_melee_box(
        self,
        *,
        reach: float,
        dmg: float,
        face: int,
        shake: float = 0.0,
        heavy: bool = False,
        burn: bool = False,
        freeze: float = 0.0,
        chain: bool = False,
    ) -> bool:
        box = self._melee_box(reach, face)
        hit = False
        for e in list(self.enemies):
            if e.alive and box.colliderect(e.rect()) and self.is_enemy_revealed(e):
                hit = True
                self.damage_enemy(e, dmg, heavy=heavy, burn=burn, freeze=freeze, chain=chain, knock=40.0 * face)
                if self.victory:
                    return True
        # Melee deflects enemy bullets inside hitbox
        self.enemy_bullets = [b for b in self.enemy_bullets if not box.collidepoint(b.x, b.y)]
        if hit and shake > 0:
            self.shake = max(self.shake, shake)
        return hit

    def _execute_special(self, pend: PendingAction) -> None:
        p = self.player
        f, face = pend.form, pend.face
        if f == "human":
            self.reveal_until = self.t + 4.0
            self._emit("radar_pulse", x=p.x, y=p.y)
        elif f == "swampfire":
            for e in list(self.enemies):
                if e.alive and 0 < (e.x - p.x) * face < 280.0 and abs(e.y - p.y) < 130.0:
                    self.damage_enemy(e, 3.0, burn=True, knock=30.0 * face)
        elif f == "humungousaur":
            p.rampage = 5.0
            self.shake = max(self.shake, 12.0)
        elif f == "bigchill":
            for e in list(self.enemies):
                if e.alive and 0 < (e.x - p.x) * face < 340.0 and abs(e.y - p.y) < 160.0:
                    self.damage_enemy(e, 1.0, freeze=3.0)
        elif f == "feedback":
            c = pend.charge_snapshot
            self.player_shots.append(
                Projectile(
                    x=p.x + face * 40.0,
                    y=p.y - 45.0,
                    vx=face * 900.0,
                    vy=0.0,
                    dmg=4.0 + c * 0.12,
                    r=18.0 + c * 0.2,
                    col=(255, 255, 120),
                    life=0.8,
                    owner="player",
                    form="feedback",
                    pierce=True,
                    chain=True,
                    heavy=True,
                )
            )
            self.shake = max(self.shake, 8.0)
        elif f == "waybig":
            for e in list(self.enemies):
                if e.alive and math.hypot(e.x - p.x, e.y - p.y) < 440.0:
                    self.damage_enemy(e, 6.0, heavy=True, knock=60.0 * (1 if e.x >= p.x else -1))
            self.enemy_bullets = [b for b in self.enemy_bullets if math.hypot(b.x - p.x, b.y - p.y) > 440.0]
            self.shake = max(self.shake, 22.0)
        elif f == "alienx":
            self.timestop = 4.0
            self._emit("timestop_start", duration=4.0)

    def _execute_dash(self, pend: PendingAction) -> None:
        p = self.player
        kind = pend.dash_kind or DASH_KIND[pend.form]
        face = pend.face
        if kind == "wave":
            self.player_shots.append(
                Projectile(
                    x=p.x + face * 30.0,
                    y=p.y - 14.0,
                    vx=face * 380.0,
                    vy=0.0,
                    dmg=3.0,
                    r=20.0,
                    col=(255, 120, 30),
                    life=1.2,
                    owner="player",
                    form="wave",
                    pierce=True,
                    burn=True,
                )
            )
        elif kind == "sweep":
            self._execute_melee_box(reach=300.0, dmg=8.0, face=face, shake=16.0, heavy=True)
        elif kind == "blink":
            # Obstacle-safe teleport: march forward up to 320px and stop before any solid wall/gate
            w, h = p.size
            max_dist = 320.0
            step = 10.0
            safe_x = p.x
            steps = int(max_dist / step)
            for i in range(1, steps + 1):
                cand_x = clamp(p.x + face * (i * step), 30.0, LEVEL_W - 30.0)
                cand = RectBox(cand_x - w * 0.5, p.y - h, w, h)
                if any(cand.colliderect(s) for s in self.solids):
                    break
                safe_x = cand_x
            old_x = p.x
            p.x = safe_x
            p.inv = max(p.inv, 0.3)
            self._emit("alienx_blink", old_x=old_x, new_x=p.x)
        else:
            # evade (human/bigchill), ram (humungousaur), zap (feedback)
            p.dash_t = 0.24 if kind == "ram" else 0.22
            p.dash_kind = kind
            p.dash_hit.clear()
            p.inv = max(p.inv, p.dash_t)

    # ---- Damage & Death ----
    def damage_enemy(
        self,
        e: EnemyActor,
        dmg: float,
        *,
        heavy: bool = False,
        burn: bool = False,
        freeze: float = 0.0,
        chain: bool = False,
        knock: float = 0.0,
        hit_set: set[int] | None = None,
    ) -> bool:
        if self.victory or not e.alive:
            return False
        base = float(dmg)
        actual = base
        if e.freeze > 0:
            actual *= 1.5
        if e.kind == "boss" and e.phase == 2 and not heavy and self.t >= self.reveal_until and e.jammer_stun <= 0:
            actual *= 0.25
            if not self.armor_warned:
                self.armor_warned = True
                self._emit("boss_armor_hint")

        e.hp -= actual
        e.flash = 0.12
        if burn:
            e.burn = 3.0
        if freeze > 0:
            cap = 0.7 if e.kind == "boss" else freeze
            e.freeze = max(e.freeze, min(freeze, cap))
            if e.freeze > 0 and e.pending_action is not None:
                e.cancel_pending()
        if knock and e.kind != "boss":
            e.x = clamp(e.x + knock, 20.0, LEVEL_W - 20.0)

        self._check_enemy_dead(e)

        if chain and not self.victory:
            others = sorted(
                (
                    o
                    for o in self.enemies
                    if o is not e and o.alive and abs(o.x - e.x) < 190.0 and (hit_set is None or id(o) not in hit_set)
                ),
                key=lambda o: abs(o.x - e.x),
            )[:2]
            for o in others:
                if hit_set is not None:
                    hit_set.add(id(o))
                self.damage_enemy(o, base * 0.6)
                if self.victory:
                    break
        return True

    def _check_enemy_dead(self, e: EnemyActor) -> None:
        if e.hp > 0 or e.dead:
            return
        e.dead = True
        e.hp = 0.0
        e.cancel_pending()
        e.anim.start(f"{e.kind}/death")
        self.kills += 1
        self.score += 2000 if e.kind == "boss" else 100
        if self.player.form == "human":
            self.player.energy = min(100.0, self.player.energy + e.en)
        self._emit("enemy_killed", enemy_id=e.enemy_id, kind=e.kind, x=e.x, y=e.y)

        if e.kind == "boss":
            # Immediate victory lock: clear all bullets & prevent any post-victory damage!
            self.victory = True
            self.player.cancel_pending("victory")
            self.player.dash_t = 0.0
            self.timestop = 0.0
            self.enemy_bullets.clear()
            self.player_shots.clear()
            for other in self.enemies:
                if other is not e and other.alive:
                    other.dead = True
                    other.hp = 0.0
                    other.cancel_pending()
            self._emit("boss_defeated")

    def hurt_player(self, dmg: float, *, proj: Projectile | None = None) -> bool:
        if self.victory or not self.player.alive:
            return False
        p = self.player
        if p.inv > 0 or p.form == "alienx" or p.dash_t > 0:
            return False
        g = p.guard
        if g in ("ghost", "godguard", "shield"):
            return False
        if g == "cosmic":
            return False if proj is not None else False
        if g == "absorb" and proj is not None:
            p.charge = min(100.0, p.charge + 12.0)
            self._emit("feedback_absorb", charge=p.charge)
            return False
        actual = float(dmg)
        if g == "armor":
            actual *= 0.2
        actual *= float(FORMS[p.form]["dmg_in"])
        p.hp = max(0.0, p.hp - actual)
        p.inv = 0.7
        self.shake = max(self.shake, 6.0)
        if p.hp <= 0:
            p.cancel_pending("death")
            p.anim.start(f"{p.form}/death")
            self._emit("player_died")
        else:
            self._emit("player_hurt", dmg=actual, hp=p.hp)
        return True

    # ---- Arena Jammer Panel (x=4720) ----
    def activate_jammer(self) -> bool:
        """Activate Boss Arena jammer panel at x=4720 to stun boss & strip phase-2 armor."""
        if self.victory or self.jammer_cd > 0:
            return False
        if abs(self.player.x - JAMMER_X) > JAMMER_RANGE:
            return False
        boss = next((e for e in self.enemies if e.kind == "boss" and e.alive), None)
        if boss is None:
            return False
        boss.jammer_stun = JAMMER_STUN_DUR
        boss.lunge_t = 0.0
        boss.cancel_pending()
        self.jammer_cd = JAMMER_COOLDOWN
        self._emit("jammer_activated", stun_dur=JAMMER_STUN_DUR)
        return True

    # ---- Enemy AI & Event-Synced Attacks ----
    def _spawn_enemy_bullet(
        self,
        e: EnemyActor,
        *,
        spread: float = 0.0,
        speed: float = 300.0,
        dmg: float = 8.0,
        r: float = 7.0,
        col: tuple[int, int, int] = (255, 90, 160),
    ) -> None:
        if self.victory:
            return
        p = self.player
        ox, oy = e.x, e.y - e.h * 0.6
        a = math.atan2((p.y - p.size[1] * 0.5) - oy, p.x - ox) + spread
        self.enemy_bullets.append(
            Projectile(
                x=ox,
                y=oy,
                vx=math.cos(a) * speed,
                vy=math.sin(a) * speed,
                dmg=dmg,
                r=r,
                col=col,
                life=4.0,
                owner="enemy",
                form=e.kind,
            )
        )

    def _update_enemy(self, e: EnemyActor, dt: float) -> None:
        if not e.alive or self.victory:
            return
        p = self.player
        e.flash = max(0.0, e.flash - dt)
        e.t += dt

        # Burn DoT ticks
        if e.burn > 0:
            e.burn = max(0.0, e.burn - dt)
            e.btick += dt
            if e.btick >= 0.5:
                e.btick -= 0.5
                self.damage_enemy(e, 1.0)
                if not e.alive or self.victory:
                    return

        # Freeze / Stun / Jammer stun halts AI & cancels pending attacks
        if e.freeze > 0:
            e.freeze = max(0.0, e.freeze - dt)
            return
        if e.stun > 0:
            e.stun = max(0.0, e.stun - dt)
            return
        if e.jammer_stun > 0:
            e.jammer_stun = max(0.0, e.jammer_stun - dt)
            return

        e.cd = max(0.0, e.cd - dt)
        dx = p.x - e.x
        dist = abs(dx)
        if e.pending_action is None and e.lunge_t <= 0:
            e.face = 1 if dx >= 0 else -1

        # Advance enemy animation clock & fire event_frame EXACTLY ONCE
        ev = e.anim.advance(dt)
        if ev is not None and e.pending_action is not None:
            self._execute_enemy_event(e, ev)
            e.pending_action = None
            if self.victory or not e.alive:
                return
        if e.anim.done and e.pending_action is None:
            e.anim.start(f"{e.kind}/idle")

        # While winding up a locked attack, hold position until clip completes
        if e.pending_action is not None:
            return

        k = e.kind
        if k == "flyer":
            e.y = 200.0 + math.sin(e.t * 2.0) * 40.0
            if dist < 520.0:
                e.x += e.face * e.spd * dt * (1.0 if dist > 140.0 else -0.5)
                if dist < 340.0 and e.cd <= 0:
                    e.pending_action = "attack"
                    e.pending_face = e.face
                    e.anim.start("flyer/attack")
                    e.cd = 2.0
            else:
                e.x += e.pdir * e.spd * 0.4 * dt
                if int(e.t / 3.0) % 2:
                    e.pdir = -1
                else:
                    e.pdir = 1

        elif k == "boss":
            e.phase = 1 if e.hp > e.max_hp * 0.5 else 2
            spd = e.spd * (1.6 if e.phase == 2 else 1.0)
            e.lunge_cd = max(0.0, e.lunge_cd - dt)
            e.sumt = max(0.0, e.sumt - dt)

            if e.lunge_t > 0:
                e.lunge_t = max(0.0, e.lunge_t - dt)
                e.x = clamp(e.x + e.lunge_dir * 430.0 * dt, ARENA_L + 120.0, LEVEL_W - 90.0)
                if e.rect().colliderect(p.rect()):
                    self.hurt_player(16.0)
                return

            if dist > 240.0:
                e.x = clamp(e.x + e.face * spd * dt, ARENA_L + 120.0, LEVEL_W - 90.0)

            # Boss attack priority: phase-2 telegraphed lunge -> summon -> 3-shot burst
            if e.phase == 2 and e.lunge_cd <= 0 and dist < 520.0:
                e.pending_action = "lunge"
                e.pending_face = e.face
                e.anim.start("boss/lunge")
                e.lunge_cd = 5.0
            elif e.sumt <= 0:
                e.pending_action = "summon"
                e.pending_face = e.face
                e.anim.start("boss/summon")
                e.sumt = 8.0
            elif e.cd <= 0:
                e.pending_action = "attack"
                e.pending_face = e.face
                e.anim.start("boss/attack")
                e.cd = 2.2 if e.phase == 1 else 1.5

        elif k == "brute":
            near = dist < 420.0 and abs(p.y - e.y) < 200.0
            if near and dist < 95.0 and e.cd <= 0:
                e.state = "attack"
                e.pending_action = "attack"
                e.pending_face = e.face
                e.anim.start("brute/attack")
                e.cd = 1.6
            elif near:
                e.state = "chase"
                e.x = clamp(e.x + e.face * e.spd * 2.0 * dt, 20.0, LEVEL_W - 20.0)
            else:
                e.state = "patrol"
                e.pdir = 1 if int(e.t / 2.5) % 2 == 0 else -1
                e.x = clamp(e.x + e.pdir * e.spd * 0.5 * dt, 20.0, LEVEL_W - 20.0)

        else:
            # walker & stealth
            near = dist < 420.0 and abs(p.y - e.y) < 200.0
            if near and dist < 340.0 and e.cd <= 0:
                e.state = "attack"
                e.pending_action = "attack"
                e.pending_face = e.face
                e.anim.start(f"{k}/attack")
                e.cd = 1.6
            elif near:
                e.state = "chase"
                e.x = clamp(e.x + e.face * e.spd * dt, 20.0, LEVEL_W - 20.0)
            else:
                e.state = "patrol"
                e.pdir = 1 if int(e.t / 2.5) % 2 == 0 else -1
                e.x = clamp(e.x + e.pdir * e.spd * 0.5 * dt, 20.0, LEVEL_W - 20.0)

    def _execute_enemy_event(self, e: EnemyActor, ev: str) -> None:
        if self.victory or not e.alive:
            return
        if ev == "shot":
            spd = 260.0 if e.kind == "flyer" else 300.0
            self._spawn_enemy_bullet(e, speed=spd)
            self._emit("enemy_shot", kind=e.kind, enemy_id=e.enemy_id)
        elif ev == "contact":
            # Brute frame-5 slam (0-indexed event_frame=4)
            slam_box = RectBox(
                e.x - (20.0 if e.pending_face > 0 else 110.0),
                e.y - e.h,
                130.0,
                e.h + 10.0,
            )
            if slam_box.colliderect(self.player.rect()):
                self.hurt_player(18.0)
            self._emit("brute_slam", enemy_id=e.enemy_id, x=e.x)
        elif ev == "triple_shot":
            for spread in (-0.25, 0.0, 0.25):
                self._spawn_enemy_bullet(e, spread=spread, speed=330.0, dmg=10.0, r=10.0, col=(140, 255, 90))
            self._emit("boss_triple_shot")
        elif ev == "lunge":
            e.lunge_t = 0.5
            e.lunge_dir = e.pending_face
            self._emit("boss_lunge_start", face=e.lunge_dir)
        elif ev == "summon":
            # Check An's one-time summon block via Story.block_summon()
            if self.story is not None and hasattr(self.story, "block_summon") and self.story.block_summon():
                self._emit("boss_summon_blocked")
                return
            active_walkers = sum(1 for o in self.enemies if o.kind == "walker" and o.alive)
            if active_walkers < 3:
                spawn_x = clamp(e.x - e.pending_face * 60.0, ARENA_L + 60.0, LEVEL_W - 60.0)
                w = EnemyActor("walker", spawn_x, enemy_id=f"summon@{int(self.t * 100)}")
                self.enemies.append(w)
                self._emit("boss_summon_spawned", x=spawn_x)

    # ---- Main Step ----
    def step(
        self,
        dt: float,
        *,
        paused: bool = False,
        story_prompt: bool = False,
        shoot_held: bool = False,
        guard_held: bool = False,
    ) -> list[dict[str, Any]]:
        """Advance combat simulation by dt. Freezes completely if paused or story_prompt is active."""
        if paused or story_prompt or dt <= 0:
            return []

        self.t += dt
        self.shake = max(0.0, self.shake - dt * 30.0)
        self.jammer_cd = max(0.0, self.jammer_cd - dt)
        p = self.player

        # Cooldowns & timers
        for k in p.cd:
            p.cd[k] = max(0.0, p.cd[k] - dt)
        p.inv = max(0.0, p.inv - dt)
        p.rampage = max(0.0, p.rampage - dt)
        p.stun = max(0.0, p.stun - dt)
        p.freeze = max(0.0, p.freeze - dt)
        self.timestop = max(0.0, self.timestop - dt)

        # Guard upkeep
        if p.guard_lock and p.guard_left > 1.0:
            p.guard_lock = False
        if guard_held and p.dash_t <= 0 and not p.guard_lock and p.guard_left > 0 and p.stun <= 0 and p.freeze <= 0:
            p.guard = GUARD_MODES[p.form]
            p.guard_left = max(0.0, p.guard_left - dt)
            if p.guard_left <= 0:
                p.guard_lock = True
            if p.guard == "regen":
                p.hp = min(p.max_hp, p.hp + 7.0 * dt)
        else:
            p.guard = None
            p.guard_left = min(2.5, p.guard_left + dt * 0.8)

        # Continuous fire (e.g. Way Big fast hold-to-fire) without resetting clip before event_frame
        if shoot_held and not self.victory and p.alive and p.stun <= 0 and p.freeze <= 0:
            if p.cd["shoot"] <= 0 and (p.pending is None or p.pending.executed or p.anim.fired):
                self.accept_action("shoot")

        # Advance player animation clock -> execute locked event EXACTLY ONCE at event_frame
        ev = p.anim.advance(dt)
        if ev is not None:
            self._execute_pending_player_action(ev)
        if p.anim.done:
            if p.pending is not None and p.pending.executed:
                p.pending = None
            if p.alive:
                p.anim.start(f"{p.form}/idle")

        # Active dash movement & ram/zap contact
        if p.dash_t > 0:
            dash_start = p.rect()
            p.dash_t = max(0.0, p.dash_t - dt)
            p.x = clamp(p.x + p.face * 900.0 * dt, 20.0, LEVEL_W - 20.0)
            if p.dash_kind in ("ram", "zap"):
                hb = dash_start.union(p.rect()).inflate(30.0, 10.0)
                for e in list(self.enemies):
                    if e.alive and id(e) not in p.dash_hit and hb.colliderect(e.rect()):
                        p.dash_hit.add(id(e))
                        self.damage_enemy(
                            e,
                            8.0 if p.dash_kind == "ram" else 4.0,
                            heavy=p.dash_kind == "ram",
                            chain=p.dash_kind == "zap",
                            knock=50.0 * p.face,
                            hit_set=p.dash_hit,
                        )
                        if self.victory:
                            break
            if p.dash_t <= 0:
                p.dash_kind = None

        # Update player projectiles
        alive_pshots: list[Projectile] = []
        for b in self.player_shots:
            b.life -= dt
            if b.life <= 0:
                continue
            b.vy += b.grav * dt
            b.x += b.vx * dt
            b.y += b.vy * dt
            removed = False
            for e in list(self.enemies):
                if e.alive and id(e) not in b.hit_ids and e.rect().inflate(b.r * 2, b.r * 2).collidepoint(b.x, b.y):
                    if self.is_enemy_revealed(e) or b.heavy:
                        b.hit_ids.add(id(e))
                        self.damage_enemy(
                            e,
                            b.dmg,
                            heavy=b.heavy,
                            burn=b.burn,
                            freeze=b.freeze,
                            chain=b.chain,
                            hit_set=b.hit_ids,
                        )
                        if not b.pierce:
                            removed = True
                            break
            if not removed and not self.victory:
                alive_pshots.append(b)
        self.player_shots = [] if self.victory else alive_pshots

        # Update enemies & enemy bullets (frozen during Alien X timestop)
        if self.timestop <= 0 and not self.victory:
            for e in list(self.enemies):
                self._update_enemy(e, dt)
                if self.victory:
                    break

            alive_eb: list[Projectile] = []
            pr = p.rect()
            for b in self.enemy_bullets:
                b.life -= dt
                if b.life <= 0:
                    continue
                b.x += b.vx * dt
                b.y += b.vy * dt
                if pr.inflate(b.r * 2, b.r * 2).collidepoint(b.x, b.y):
                    self.hurt_player(b.dmg, proj=b)
                    continue
                alive_eb.append(b)
            self.enemy_bullets = [] if self.victory else alive_eb

        return self.pop_events()
