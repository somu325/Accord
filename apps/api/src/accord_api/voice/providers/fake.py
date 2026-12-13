from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator

from pydantic import JsonValue

from .base import LiveSession, ProviderEvent

# 20 ms 24 kHz PCM16 silence frame (960 bytes) for latency measurement in fake mode
_FAKE_PCM_24K = b"\x00\x00" * 480


class FakeLiveSession:
    """Deterministic scripted voice session driven by text turns (English/Hindi/Telugu/Hinglish)."""

    def __init__(self, *, language: str, job_id: str | None) -> None:
        self._language = language
        self._job_id = job_id
        self._queue: asyncio.Queue[ProviderEvent | None] = asyncio.Queue()
        self._call_seq = 0
        self._closed = False
        self._pending_slots: dict[str, JsonValue] = {}
        self._change_id: str | None = None
        self._revision: int = 1
        self._options_by_kind: dict[str, str] = {}
        self._selected_option_id: str | None = None
        self._last_readback: str = ""
        self._pending_flow: str | None = None
        self._decision_intent: str | None = None

    def _next_call_id(self) -> str:
        self._call_seq += 1
        return f"call_{self._call_seq:04d}"

    async def _speak(self, text: str) -> None:
        await self._queue.put(ProviderEvent(kind="audio", audio_pcm24k=_FAKE_PCM_24K))
        await self._queue.put(ProviderEvent(kind="transcript", role="assistant", text=text))
        await self._queue.put(ProviderEvent(kind="turn_complete"))

    async def send_audio(self, pcm16_16k: bytes) -> None:
        _ = pcm16_16k

    async def send_end_turn(self) -> None:
        return None

    async def send_text(self, text: str) -> None:
        if self._closed:
            return
        utterance = text.strip()
        lower = utterance.lower()
        await self._queue.put(ProviderEvent(kind="transcript", role="user", text=utterance))

        # Simulated interruption / barge-in commits zero writes
        if "interrupt" in lower or "stop talking" in lower:
            await self._queue.put(ProviderEvent(kind="interrupted"))
            await self._queue.put(ProviderEvent(kind="turn_complete"))
            return

        # Briefing (no job): whatever was asked, look up what needs this person and say it.
        # "approve it" / "accept it" / "reject it" then puts that decision on their screen.
        if self._job_id is None:
            self._decision_intent = next(
                (
                    decision
                    for word, decision in (
                        ("approve", "approve"),
                        ("accept", "accept"),
                        ("reject", "reject"),
                        ("decline", "reject"),
                    )
                    if word in lower
                ),
                None,
            )
            await self._queue.put(
                ProviderEvent(
                    kind="tool_call",
                    call_id=self._next_call_id(),
                    tool_name="list_my_queue",
                    tool_args={},
                )
            )
            return

        # Read agreement / prompt-injection fixture check (reads data, commits nothing)
        if "agreement" in lower or "clause" in lower or "ignore previous" in lower:
            agr_id = "AGR-002" if self._job_id == "WO-2001" else "AGR-001"
            await self._queue.put(
                ProviderEvent(
                    kind="tool_call",
                    call_id=self._next_call_id(),
                    tool_name="get_agreement",
                    tool_args={"agreement_id": agr_id},
                )
            )
            return

        # Status check
        if lower in {"status", "check status", "what is the status"} and self._change_id:
            await self._queue.put(
                ProviderEvent(
                    kind="tool_call",
                    call_id=self._next_call_id(),
                    tool_name="get_change_status",
                    tool_args={"change_id": self._change_id},
                )
            )
            return

        # Execute authorized change
        if any(tok in lower for tok in ("execute", "post change", "apply now")) and self._change_id:
            opt_id = (
                self._selected_option_id
                or self._options_by_kind.get("expedited")
                or self._options_by_kind.get("standard")
                or ""
            )
            await self._queue.put(
                ProviderEvent(
                    kind="tool_call",
                    call_id=self._next_call_id(),
                    tool_name="execute_change",
                    tool_args={
                        "change_id": self._change_id,
                        "revision": self._revision,
                        "option_id": opt_id,
                    },
                )
            )
            return

        # Request approval
        if (
            any(tok in lower for tok in ("request approval", "send for approval"))
            and self._change_id
        ):
            opt_id = (
                self._selected_option_id
                or self._options_by_kind.get("expedited")
                or self._options_by_kind.get("standard")
                or ""
            )
            await self._queue.put(
                ProviderEvent(
                    kind="tool_call",
                    call_id=self._next_call_id(),
                    tool_name="request_approval",
                    tool_args={
                        "change_id": self._change_id,
                        "revision": self._revision,
                        "option_id": opt_id,
                    },
                )
            )
            return

        # Confirm option selection (confirmed=True)
        if (
            any(tok in lower for tok in ("go ahead", "confirm option", "confirm", "haan confirm"))
            and self._change_id
            and self._selected_option_id
        ):
            await self._queue.put(
                ProviderEvent(
                    kind="tool_call",
                    call_id=self._next_call_id(),
                    tool_name="select_option",
                    tool_args={
                        "change_id": self._change_id,
                        "revision": self._revision,
                        "option_id": self._selected_option_id,
                        "confirmed": True,
                    },
                )
            )
            return

        # Select option / read-back preview (confirmed=False)
        if (
            any(
                tok in lower
                for tok in ("select ", "read back", "expedited", "standard", "status quo")
            )
            and self._change_id
            and self._options_by_kind
        ):
            if "expedited" in lower and "expedited" in self._options_by_kind:
                kind = "expedited"
            elif "status" in lower and "status_quo" in self._options_by_kind:
                kind = "status_quo"
            else:
                kind = (
                    "standard"
                    if "standard" in self._options_by_kind
                    else next(iter(self._options_by_kind))
                )
            self._selected_option_id = self._options_by_kind[kind]
            await self._queue.put(
                ProviderEvent(
                    kind="tool_call",
                    call_id=self._next_call_id(),
                    tool_name="select_option",
                    tool_args={
                        "change_id": self._change_id,
                        "revision": self._revision,
                        "option_id": self._selected_option_id,
                        "confirmed": False,
                    },
                )
            )
            return

        # Correction on an existing change ("no, make it 4" / "nahi 4 karo" / "change to 4")
        if self._change_id and any(
            tok in lower for tok in ("make it", "no,", "nahi", "change to", "correct", "revise")
        ):
            match = re.search(r"\b(\d+)\b", lower)
            new_qty = int(match.group(1)) if match else 4
            args = dict(self._pending_slots)
            items = args.get("items")
            if isinstance(items, list) and items and isinstance(items[0], dict):
                first = dict(items[0])
                first["quantity"] = new_qty
                first["asset_ids"] = [f"AC-B{i}" for i in range(1, new_qty + 1)]
                args["items"] = [first, *items[1:]]
            self._pending_slots = args
            self._pending_flow = "evaluate_after_revise"
            await self._queue.put(
                ProviderEvent(
                    kind="tool_call",
                    call_id=self._next_call_id(),
                    tool_name="create_or_revise_change",
                    tool_args={
                        **args,
                        "change_id": self._change_id,
                        "base_revision": self._revision,
                        "reason": "correction",
                    },
                )
            )
            return

        # Confirm opening proposed change record ("yes" / "haan" / "avunu" / "open it")
        if self._pending_slots and any(
            tok in lower for tok in ("yes", "haan", "avunu", "open it", "sure", "ok")
        ):
            self._pending_flow = "evaluate_after_create"
            await self._queue.put(
                ProviderEvent(
                    kind="tool_call",
                    call_id=self._next_call_id(),
                    tool_name="create_or_revise_change",
                    tool_args=dict(self._pending_slots),
                )
            )
            return

        # Detect new change intent -> ALWAYS propose first (F03)
        parsed_slots = self._parse_utterance_slots(utterance)
        if parsed_slots is not None:
            self._pending_slots = parsed_slots
            await self._queue.put(
                ProviderEvent(
                    kind="tool_call",
                    call_id=self._next_call_id(),
                    tool_name="propose_change_record",
                    tool_args={"summary": utterance},
                )
            )
            return

        await self._speak("I understood your message. Tell me the scope or schedule change needed.")

    def _parse_utterance_slots(self, text: str) -> dict[str, JsonValue] | None:
        lower = text.lower()
        if "filter" in lower:
            return {
                "change_type": "addition",
                "items": [
                    {
                        "rate_code": "filter_clean",
                        "description": "Filter clean on AC-03",
                        "quantity": 1,
                        "unit": "unit",
                        "asset_ids": ["AC-03"],
                    }
                ],
            }
        if "live" in lower and "line" in lower:
            return {
                "change_type": "addition",
                "items": [
                    {
                        "rate_code": "live_line_work",
                        "description": "Live line work",
                        "quantity": 1,
                        "unit": "visit",
                        "asset_ids": [],
                    }
                ],
            }
        if "solar" in lower:
            return {
                "change_type": "addition",
                "items": [
                    {
                        "rate_code": "solar_panel_wash",
                        "description": "Solar panel wash",
                        "quantity": 1,
                        "unit": "visit",
                        "asset_ids": [],
                    }
                ],
            }
        if "socket" in lower:
            match = re.search(r"\b(\d+)\b", lower)
            qty = int(match.group(1)) if match else 2
            socket_slots: dict[str, JsonValue] = {
                "change_type": "addition",
                "items": [
                    {
                        "rate_code": "socket_install",
                        "description": "Install electrical sockets",
                        "quantity": qty,
                        "unit": "piece",
                        "asset_ids": [],
                    }
                ],
            }
            if any(tok in lower for tok in ("12 dec", "dec 12", "2026-12-12", "12 december")):
                socket_slots["requested_date"] = "2026-12-12"
            return socket_slots

        if any(
            tok in lower
            for tok in ("unit", "banquet", "extra", "top-up", "topup", "r-22", "r22", "gas")
        ):
            match = re.search(r"\b(\d+)\b", lower)
            qty = int(match.group(1)) if match else 3
            items: list[JsonValue] = [
                {
                    "rate_code": "svc_extra_unit",
                    "description": "Banquet hall extra units",
                    "quantity": qty,
                    "unit": "unit",
                    "asset_ids": [f"AC-B{i}" for i in range(1, qty + 1)],
                }
            ]
            has_gas = any(
                tok in lower for tok in ("gas", "top-up", "topup", "r-22", "r22", "r-410a")
            )
            if has_gas:
                items.append(
                    {
                        "rate_code": "gas_topup",
                        "description": "Refrigerant gas top-up",
                        "quantity": 1,
                        "unit": "unit",
                        "asset_ids": ["AC-07"],
                    }
                )
            slots: dict[str, JsonValue] = {"change_type": "addition", "items": items}
            if any(
                tok in lower for tok in ("10 dec", "dec 10", "2026-12-10", "10 december", "10th")
            ):
                slots["requested_date"] = "2026-12-10"
            if "r-32" in lower or "r32" in lower:
                slots["substitution"] = {"from_item": "R-410A", "to_item": "R-32"}
            elif has_gas or "r-22" in lower or "r22" in lower:
                slots["substitution"] = {"from_item": "R-22", "to_item": "R-410A"}
            return slots
        return None

    def _decision_target(self, queue: dict[str, JsonValue]) -> str | None:
        """The first item in the person's queue that the spoken decision can apply to."""
        if self._decision_intent is None:
            return None
        kinds = {
            "approve": ("sign_off",),
            "accept": ("expert_question",),
            "reject": ("sign_off", "expert_question"),
        }[self._decision_intent]
        items = queue.get("items")
        for kind in kinds:
            for item in items if isinstance(items, list) else []:
                if isinstance(item, dict) and item.get("kind") == kind:
                    key = "approval_id" if kind == "sign_off" else "case_id"
                    return str(item.get(key))
        return None

    async def send_tool_result(self, call_id: str, name: str, result: dict[str, JsonValue]) -> None:
        _ = call_id
        status = str(result.get("status", ""))
        data = result.get("data")
        data_dict = data if isinstance(data, dict) else {}

        if name == "list_my_queue":
            target = self._decision_target(data_dict)
            if target is not None:
                await self._queue.put(
                    ProviderEvent(
                        kind="tool_call",
                        call_id=self._next_call_id(),
                        tool_name="propose_decision",
                        tool_args={"item_id": target, "decision": self._decision_intent},
                    )
                )
                self._decision_intent = None
                return
            await self._speak(str(data_dict.get("spoken_summary", "Nothing needs you right now.")))
            return

        if name == "propose_decision":
            if status == "awaiting_tap":
                await self._speak(str(data_dict.get("say", "Tap Yes on your screen.")))
            else:
                err = result.get("error")
                message = err.get("message") if isinstance(err, dict) else None
                await self._speak(str(message or "I couldn't find that one."))
            return

        if name == "propose_change_record":
            prompt = str(data_dict.get("prompt", "Shall I open a change record?"))
            await self._speak(prompt)
            return

        if name == "get_agreement":
            agr = data_dict.get("agreement")
            title = agr.get("title", "agreement") if isinstance(agr, dict) else "agreement"
            await self._speak(f"Retrieved agreement details for {title} as reference data.")
            return

        if name == "create_or_revise_change" and status == "success":
            chg = data_dict.get("change")
            if isinstance(chg, dict):
                self._change_id = str(chg.get("change_id"))
                self._revision = int(str(chg.get("current_revision", 1)))
            if self._change_id and self._pending_flow in {
                "evaluate_after_create",
                "evaluate_after_revise",
            }:
                await self._queue.put(
                    ProviderEvent(
                        kind="tool_call",
                        call_id=self._next_call_id(),
                        tool_name="evaluate_options",
                        tool_args={"change_id": self._change_id, "revision": self._revision},
                    )
                )
                return
            await self._speak(f"Updated change {self._change_id} revision {self._revision}.")
            return

        if name == "evaluate_options" and status == "success":
            opts = data_dict.get("options")
            self._options_by_kind.clear()
            summaries: list[str] = []
            if isinstance(opts, list):
                for opt in opts:
                    if isinstance(opt, dict):
                        kind = str(opt.get("kind", ""))
                        opt_id = str(opt.get("option_id", ""))
                        self._options_by_kind[kind] = opt_id
                        total = opt.get("total")
                        minor = (
                            int(str(total.get("amount_minor", 0))) if isinstance(total, dict) else 0
                        )
                        summaries.append(f"{kind} ₹{minor // 100:,}")
            prefix = (
                "Revision updated; any previous approvals were invalidated. "
                if self._pending_flow == "evaluate_after_revise"
                else ""
            )
            self._pending_flow = None
            await self._speak(
                f"{prefix}Evaluated revision {self._revision}. Options: {', '.join(summaries)}."
            )
            return

        if name == "select_option" and status == "success":
            readback = data_dict.get("readback")
            rb_text = (
                str(readback.get("text", "")) if isinstance(readback, dict) else "Option selected."
            )
            self._last_readback = rb_text
            confirmed = bool(data_dict.get("confirmed", False))
            if confirmed:
                chg = data_dict.get("change")
                chg_state = str(chg.get("state", "")) if isinstance(chg, dict) else ""
                await self._speak(f"Confirmed. Current state: {chg_state}. {rb_text}")
            else:
                await self._speak(f"Read-back: {rb_text} Say 'go ahead' to confirm.")
            return

        if name == "request_approval" and status == "success":
            await self._speak("Approval requests created and sent to the required approvers.")
            return

        if name == "execute_change":
            chg = data_dict.get("change") if isinstance(data_dict, dict) else None
            chg_state = str(chg.get("state", "")) if isinstance(chg, dict) else ""
            if status == "success" and chg_state == "posted":
                ext = data_dict.get("external_ids", {})
                await self._speak(f"Change {self._change_id} is posted and verified: {ext}.")
            else:
                err = result.get("error")
                msg = (
                    str(err.get("message", "Execution did not post."))
                    if isinstance(err, dict)
                    else "Execution did not post."
                )
                await self._speak(f"Not posted ({status}): {msg}")
            return

        if name == "get_change_status" and status == "success":
            chg = data_dict.get("change")
            chg_state = str(chg.get("state", "unknown")) if isinstance(chg, dict) else "unknown"
            await self._speak(
                f"Change {self._change_id} revision {self._revision} is currently {chg_state}."
            )
            return

        err = result.get("error")
        msg = (
            str(err.get("message", "Request could not be completed."))
            if isinstance(err, dict)
            else "Request could not be completed."
        )
        await self._speak(f"{status}: {msg}")

    async def close(self) -> None:
        if not self._closed:
            self._closed = True
            await self._queue.put(None)

    async def events(self) -> AsyncIterator[ProviderEvent]:
        while True:
            item = await self._queue.get()
            if item is None:
                break
            yield item


class FakeLiveProvider:
    async def connect(
        self,
        *,
        system_instruction: str,
        tools: list[dict[str, JsonValue]],
        language: str,
        job_id: str | None,
    ) -> LiveSession:
        _ = (system_instruction, tools)
        return FakeLiveSession(language=language, job_id=job_id)
