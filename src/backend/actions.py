"""Game action definitions and dispatcher for network replication.

Every game-state-mutating operation is represented as a GameAction.
The ActionDispatcher executes actions locally and (in network mode)
sends them to the remote peer for replay.
"""

from dataclasses import dataclass, field, asdict
from typing import Optional

from src.backend.board import PlayerZone, BackHolomemSlot
from src.backend.cards import Card, Deck
from src.backend.engine import GameEngine
from src.backend.network import NetworkManager, ConnectionState


@dataclass
class ActionParams:
    """Parameters for a game action. All fields are optional; each action type uses a subset."""
    uid: Optional[int] = None
    count: Optional[int] = None
    slot: Optional[str] = None
    back_index: Optional[int] = None
    face_up: Optional[bool] = None
    target_slot: Optional[str] = None
    target_back_index: Optional[int] = None
    source_slot: Optional[str] = None
    source_back_index: Optional[int] = None
    dest_slot: Optional[str] = None
    resting: Optional[bool] = None
    amount: Optional[int] = None
    order: Optional[list[int]] = None

    def to_dict(self) -> dict:
        """Serialize to dict, omitting None values."""
        return {k: v for k, v in asdict(self).items() if v is not None}

    @classmethod
    def from_dict(cls, data: dict) -> "ActionParams":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class GameAction:
    """A serializable game action."""
    action_type: str
    params: ActionParams = field(default_factory=ActionParams)

    def to_dict(self) -> dict:
        return {"action_type": self.action_type, "params": self.params.to_dict()}

    @classmethod
    def from_dict(cls, data: dict) -> "GameAction":
        return cls(
            action_type=data["action_type"],
            params=ActionParams.from_dict(data.get("params", {}))
        )


class ActionDispatcher:
    """Executes game actions locally and sends them to the network peer.

    In local (non-network) mode, actions are simply executed on the engine.
    In network mode, actions are also serialized and sent to the remote peer.
    Remote actions are replayed from the opponent's perspective using swap_players().
    """

    def __init__(self, engine: GameEngine, network: Optional[NetworkManager] = None):
        self.engine = engine
        self.network = network

    @property
    def is_network_game(self) -> bool:
        return (self.network is not None and
                self.network.state == ConnectionState.IN_GAME)

    def execute(self, action: GameAction):
        """Execute an action locally and send to the remote peer."""
        self._execute_local(action)
        if self.is_network_game:
            self.network.send_action(action.to_dict())

    def execute_remote(self, action: GameAction):
        """Execute an action received from the remote peer.

        Temporarily swaps perspectives so the action operates on the
        opponent's zone from our point of view.
        """
        self.engine.swap_players()
        try:
            self._execute_local(action)
        finally:
            self.engine.swap_players()

    # ========== Local Execution ==========

    def _execute_local(self, action: GameAction):
        """Map an action type to engine method calls."""
        p = action.params
        at = action.action_type
        engine = self.engine
        zone = engine.board.player_zone

        if at == "draw_cards":
            engine.draw_cards(p.count)

        elif at == "shuffle_deck":
            self._reorder_deck(zone.main_deck, p.order)

        elif at == "deck_to_holo_power":
            zone.move_deck_to_holo_power()

        elif at == "hand_to_deck":
            card = engine.player.hand.find_by_uid(p.uid)
            if card:
                engine.send_hand_to_deck(card)

        elif at == "all_hand_to_deck":
            engine.send_hand_to_deck(None)

        elif at == "hand_to_deck_bottom":
            card = engine.player.hand.find_by_uid(p.uid)
            if card:
                engine.send_hand_to_deck_bottom(card)

        elif at == "hand_to_archive":
            card = engine.player.hand.find_by_uid(p.uid)
            if card:
                engine.send_hand_to_archive(card)

        elif at == "play_support":
            card = engine.player.hand.find_by_uid(p.uid)
            if card:
                engine.play_support_from_hand(card)

        elif at == "place_holomem":
            card = self._find_card(p.uid)
            if card:
                self._remove_card_from_source(card)
                slot_data = BackHolomemSlot(
                    card=card, attached_cheers=Deck(), attached_supports=Deck(),
                    face_up=p.face_up, stacked_cards=Deck(), resting=False,
                    damage=0)
                if p.slot == "center":
                    zone.center = slot_data
                elif p.slot == "back":
                    zone.add_to_back(slot_data)

        elif at == "bloom":
            card = engine.player.hand.find_by_uid(p.uid)
            if card:
                slot_data = self._get_slot(zone, p.target_slot, p.target_back_index)
                if slot_data:
                    old_card = slot_data["card"]
                    slot_data.get("stacked_cards", Deck()).add_to_bottom([old_card])
                    slot_data["card"] = card
                    engine.player.hand.remove(card)

        elif at == "move_holomem":
            source_data = self._get_slot(zone, p.source_slot, p.source_back_index)
            if source_data:
                self._clear_slot(zone, p.source_slot, p.source_back_index)
                self._set_slot(zone, p.dest_slot, source_data)

        elif at == "flip_card":
            slot_data = self._get_slot(zone, p.slot, p.back_index)
            if slot_data:
                slot_data["face_up"] = not slot_data.get("face_up", True)

        elif at == "rest_wake":
            slot_data = self._get_slot(zone, p.slot, p.back_index)
            if slot_data:
                slot_data["resting"] = p.resting

        elif at == "damage":
            slot_data = self._get_slot(zone, p.slot, p.back_index)
            if slot_data:
                slot_data["damage"] = slot_data.get("damage", 0) + p.amount

        elif at == "reset_damage":
            slot_data = self._get_slot(zone, p.slot, p.back_index)
            if slot_data:
                slot_data["damage"] = max(0, slot_data.get("damage", 0) - p.amount)

        elif at == "slot_to_hand":
            slot_data = self._get_slot(zone, p.slot, p.back_index)
            if slot_data:
                engine.move_slot_to_hand(slot_data)
                self._clear_slot(zone, p.slot, p.back_index)

        elif at == "slot_to_archive":
            slot_data = self._get_slot(zone, p.slot, p.back_index)
            if slot_data:
                zone.archive_slot(slot_data)
                self._clear_slot(zone, p.slot, p.back_index)

        elif at == "attach_cheer":
            card = self._find_card(p.uid)
            if card:
                self._remove_card_from_source(card)
                slot_data = self._get_slot(zone, p.target_slot, p.target_back_index)
                if slot_data:
                    PlayerZone.attach_cheer(slot_data, card)

        elif at == "attach_support":
            card = self._find_card(p.uid)
            if card:
                self._remove_card_from_source(card)
                slot_data = self._get_slot(zone, p.target_slot, p.target_back_index)
                if slot_data:
                    PlayerZone.attach_support(slot_data, card)

        elif at == "holo_power_to_archive":
            zone.move_holo_power_to_archive(p.count)

        elif at == "cheer_to_life":
            zone.add_cheer_to_life(p.count)

        elif at == "life_to_deck":
            zone.send_life_to_deck()

        elif at == "archive_to_hand":
            card = zone.archive.find_by_uid(p.uid)
            if card:
                engine.send_archive_to_hand(card)

        elif at == "archive_to_deck":
            card = zone.archive.find_by_uid(p.uid)
            if card:
                zone.send_archive_to_deck(card)

        elif at == "archive_to_support_in_effect":
            card = zone.archive.find_by_uid(p.uid)
            if card:
                zone.archive.remove(card)
                zone.support_in_effect.add_to_top([card])

        elif at == "deck_peek_to_hand":
            card = zone.main_deck.find_by_uid(p.uid)
            if card:
                zone.main_deck.remove(card)
                engine.player.hand.add_to_bottom([card])

        elif at == "deck_peek_to_archive":
            card = zone.main_deck.find_by_uid(p.uid)
            if card:
                zone.main_deck.remove(card)
                zone.archive.add_to_top([card])

        elif at == "deck_peek_to_bottom":
            card = zone.main_deck.find_by_uid(p.uid)
            if card:
                zone.main_deck.remove(card)
                zone.main_deck.add_to_bottom([card])

        elif at == "stack_to_hand":
            slot_data = self._get_slot(zone, p.slot, p.back_index)
            if slot_data:
                card = self._find_in_stack(slot_data, p.uid)
                if card:
                    self._remove_from_stack(slot_data, card)
                    engine.player.hand.add_to_bottom([card])

        elif at == "stack_to_archive":
            slot_data = self._get_slot(zone, p.slot, p.back_index)
            if slot_data:
                card = self._find_in_stack(slot_data, p.uid)
                if card:
                    self._remove_from_stack(slot_data, card)
                    zone.archive.add_to_top([card])

        elif at == "stack_to_deck":
            slot_data = self._get_slot(zone, p.slot, p.back_index)
            if slot_data:
                card = self._find_in_stack(slot_data, p.uid)
                if card:
                    self._remove_from_stack(slot_data, card)
                    if card.card_type == "cheer":
                        zone.cheer_deck.add_to_top([card])
                    else:
                        zone.main_deck.add_to_top([card])

        elif at == "support_to_archive":
            card = zone.support_in_effect.find_by_uid(p.uid)
            if card:
                zone.archive_support_in_effect(card)

        elif at == "switch_turn":
            engine.switch_turn()

    # ========== Helper Methods ==========

    def _find_card(self, uid: int) -> Optional[Card]:
        """Find a card by UID across all piles in the current player's zone and hand."""
        engine = self.engine
        zone = engine.board.player_zone

        # Check hand
        card = engine.player.hand.find_by_uid(uid)
        if card:
            return card

        # Check all zone piles
        for pile in (zone.main_deck, zone.cheer_deck, zone.archive,
                     zone.life, zone.holo_power, zone.support_in_effect):
            card = pile.find_by_uid(uid)
            if card:
                return card

        # Check slot cards and attachments
        for slot_data in self._all_slots(zone):
            if slot_data["card"].uid == uid:
                return slot_data["card"]
            for sub_pile in ("stacked_cards", "attached_cheers", "attached_supports"):
                card = slot_data.get(sub_pile, Deck()).find_by_uid(uid)
                if card:
                    return card

        return None

    def _remove_card_from_source(self, card: Card):
        """Remove a card from wherever it currently is (hand, piles, or slot attachments)."""
        engine = self.engine
        zone = engine.board.player_zone

        if engine.player.hand.remove(card):
            return

        for pile in (zone.main_deck, zone.cheer_deck, zone.archive,
                     zone.life, zone.holo_power, zone.support_in_effect):
            if pile.remove(card):
                return

        for slot_data in self._all_slots(zone):
            for sub_pile in ("stacked_cards", "attached_cheers", "attached_supports"):
                deck = slot_data.get(sub_pile, Deck())
                if deck.remove(card):
                    return

    @staticmethod
    def _all_slots(zone: PlayerZone):
        """Yield all occupied HolomemSlots in the zone."""
        if zone.center:
            yield zone.center
        if zone.collab:
            yield zone.collab
        for slot in zone.back:
            yield slot

    @staticmethod
    def _get_slot(zone: PlayerZone, slot_name: str,
                  back_index: Optional[int] = None):
        """Get a HolomemSlot by name and optional back_index."""
        if slot_name == "center":
            return zone.center
        elif slot_name == "collab":
            return zone.collab
        elif slot_name == "back" and back_index is not None:
            back = zone.back
            if back_index < len(back):
                return back[back_index]
        return None

    @staticmethod
    def _clear_slot(zone: PlayerZone, slot_name: str,
                    back_index: Optional[int] = None):
        """Clear a slot (set to None or remove from back)."""
        if slot_name == "center":
            zone.center = None
        elif slot_name == "collab":
            zone.collab = None
        elif slot_name == "back" and back_index is not None:
            zone.pop_from_back(back_index)

    @staticmethod
    def _set_slot(zone: PlayerZone, slot_name: str, data):
        """Set a slot (center/collab) or append to back."""
        if slot_name == "center":
            zone.center = data
        elif slot_name == "collab":
            zone.collab = data
        elif slot_name == "back":
            zone.add_to_back(data)

    @staticmethod
    def _find_in_stack(slot_data, uid: int) -> Optional[Card]:
        """Find a card by UID in a slot's stacked/attached piles."""
        for pile_name in ("stacked_cards", "attached_supports", "attached_cheers"):
            deck = slot_data.get(pile_name, Deck())
            card = deck.find_by_uid(uid)
            if card:
                return card
        return None

    @staticmethod
    def _remove_from_stack(slot_data, card: Card):
        """Remove a card from a slot's stacked/attached piles."""
        for pile_name in ("stacked_cards", "attached_supports", "attached_cheers"):
            deck = slot_data.get(pile_name, Deck())
            if deck.remove(card):
                return

    @staticmethod
    def _reorder_deck(deck: Deck, uid_order: list[int]):
        """Reorder a deck to match the given UID order."""
        new_cards = []
        for uid in uid_order:
            card = deck.find_by_uid(uid)
            if card:
                deck.remove(card)
                new_cards.append(card)
        # Prepend any remaining cards (shouldn't happen if synced correctly)
        remaining = deck.cards
        deck._cards = new_cards + remaining
