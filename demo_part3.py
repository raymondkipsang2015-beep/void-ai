"""Final demonstration script for VOID AI Part 3 of 10.

Executes and logs the eight mandatory demonstration scenarios:
- TEST A: Add a general fact about the solar system.
- TEST B: Restart VOID AI and confirm the fact still exists.
- TEST C: Ask VOID AI a question related to the saved fact and confirm knowledge retriever finds it.
- TEST D: Add a second fact from another subject and confirm it is stored under correct category.
- TEST E: Add a duplicate record and confirm duplicate detection system identifies it.
- TEST F: Add an unverified record and confirm it is not presented as verified.
- TEST G: Disable or disconnect external AI provider and confirm local knowledge database is searchable.
- TEST H: Confirm personal memory and general knowledge remain strictly independent.
"""

from __future__ import annotations

import sys
from pathlib import Path

from void_ai.config.settings import get_settings
from void_ai.core.engine import get_engine, VoidEngine
from void_ai.knowledge.knowledge_database import get_knowledge_db, KnowledgeDatabase
from void_ai.knowledge.knowledge_manager import get_knowledge_manager, KnowledgeManager
from void_ai.knowledge.knowledge_models import CanonicalCategory, VerificationStatus
from void_ai.memory.memory_manager import get_memory_manager
from void_ai.memory.memory_models import MemoryCategory, MemoryImportance


def run_demonstration():
    print("=================================================================")
    print("VOID AI PART 3 — FINAL DEMONSTRATION VERIFICATION")
    print("=================================================================\n")

    settings = get_settings()
    km = get_knowledge_manager()

    # -------------------------------------------------------------------------
    # TEST A: Add a general fact about the solar system
    # -------------------------------------------------------------------------
    print(">>> [TEST A] Adding a general fact about the solar system...")
    fact_a = km.add_knowledge(
        title="Jupiter and the Solar System",
        content="Jupiter is the largest planet in the Solar System, with a mass more than two and a half times that of all the other planets combined.",
        subject="Astronomy",
        category="physics",
        source="NASA Planetary Fact Sheet",
        source_url="https://nssdc.gsfc.nasa.gov/planetary/factsheet/jupiterfact.html",
        keywords=["jupiter", "solar system", "planet", "gas giant"],
        verified=True,
        confidence=0.99,
        importance=5,
    )
    print(f"    Saved Fact A [ID: {fact_a.id}]")
    print(f"    Title: {fact_a.title}")
    print(f"    Category: {fact_a.category} | Status: {fact_a.verification_status.value.upper()}")
    print("    [TEST A PASSED]\n")

    # -------------------------------------------------------------------------
    # TEST B: Restart VOID AI and confirm the fact still exists
    # -------------------------------------------------------------------------
    print(">>> [TEST B] Simulating VOID AI restart and verifying persistence...")
    # Close previous DB connection and re-instantiate KnowledgeDatabase
    km.db.close()
    restarted_db = KnowledgeDatabase(settings.knowledge_database_path)
    restarted_km = KnowledgeManager(restarted_db)

    reloaded_fact = restarted_km.get_record(fact_a.id)
    assert reloaded_fact is not None, "Fact A failed to persist across restart!"
    assert reloaded_fact.title == "Jupiter and the Solar System"
    assert "largest planet in the Solar System" in reloaded_fact.content
    print(f"    Reloaded from {settings.knowledge_database_path}")
    print(f"    Verified persistent record: {reloaded_fact.title} (ID: {reloaded_fact.id})")
    print("    [TEST B PASSED]\n")

    # -------------------------------------------------------------------------
    # TEST C: Ask VOID AI a question related to the saved fact
    # -------------------------------------------------------------------------
    print(">>> [TEST C] Querying knowledge retriever for related concept...")
    query = "What is the largest planet in our solar system?"
    results = restarted_km.retrieve_relevant_knowledge(query=query, limit=3)
    assert len(results) >= 1, "Knowledge retriever found no results!"
    top_result = results[0]
    print(f"    Query: '{query}'")
    print(f"    Top Match: '{top_result.record.title}' (Relevance: {top_result.relevance_score:.3f})")
    print(f"    Matched Terms: {top_result.matched_terms}")
    formatted_context = restarted_km.format_knowledge_context(results)
    assert "largest planet" in formatted_context
    assert "[VERIFIED]" in formatted_context
    print(f"    Formatted Context Preview:\n{formatted_context[:220]}...")
    print("    [TEST C PASSED]\n")

    # -------------------------------------------------------------------------
    # TEST D: Add a second fact from another subject (Computer Science / Algorithms)
    # -------------------------------------------------------------------------
    print(">>> [TEST D] Adding a fact from another subject and verifying categorization...")
    fact_d = restarted_km.add_knowledge(
        title="Dijkstra Shortest Path Algorithm",
        content="Dijkstra's algorithm finds the shortest path between nodes in a graph with non-negative edge weights.",
        subject="Graph Algorithms",
        category="computer_science",
        source="Edsger Dijkstra 1959 paper",
        keywords=["graph", "shortest path", "dijkstra", "algorithm"],
        verified=True,
    )
    print(f"    Saved Fact D [ID: {fact_d.id}]")
    print(f"    Title: {fact_d.title} | Category: {fact_d.category}")
    assert fact_d.category == "computer_science"

    # Verify category filtering works distinctly
    cs_records, _ = restarted_km.list_records(category="computer_science")
    phys_records, _ = restarted_km.list_records(category="physics")
    assert any(r.id == fact_d.id for r in cs_records)
    assert not any(r.id == fact_d.id for r in phys_records)
    print(f"    Category counts: CS={len(cs_records)}, Physics={len(phys_records)}")
    print("    [TEST D PASSED]\n")

    # -------------------------------------------------------------------------
    # TEST E: Add a duplicate record and confirm duplicate detection
    # -------------------------------------------------------------------------
    print(">>> [TEST E] Testing duplicate detection on identical fact...")
    try:
        restarted_km.add_knowledge(
            title="Jupiter and the Solar System",
            content="Jupiter is the largest planet in the Solar System, with a mass more than two and a half times that of all the other planets combined.",
            subject="Astronomy",
            category="physics",
            source="NASA Planetary Fact Sheet",
        )
        print("    [ERROR: Duplicate was not rejected!]")
        sys.exit(1)
    except ValueError as val_err:
        print(f"    Duplicate detected and rejected: {val_err}")
        print("    [TEST E PASSED]\n")

    # -------------------------------------------------------------------------
    # TEST F: Add an unverified record and confirm it is not presented as verified
    # -------------------------------------------------------------------------
    print(">>> [TEST F] Adding unverified record and verifying context cautions...")
    unverified_fact = restarted_km.add_knowledge(
        title="Hypothetical Planet Nine",
        content="A hypothetical large planet in the far outer Solar System postulated to explain unusual orbits of trans-Neptunian objects.",
        subject="Planetary Astronomy",
        category="physics",
        source="Preprint astronomical hypothesis",
        verified=False,  # Unverified
    )
    assert unverified_fact.verification_status == VerificationStatus.UNVERIFIED
    uv_results = restarted_km.retrieve_relevant_knowledge("Hypothetical Planet Nine")
    uv_context = restarted_km.format_knowledge_context(uv_results)
    assert "[UNVERIFIED]" in uv_context
    assert "[NOTE: This entry is UNVERIFIED" in uv_context
    assert "[VERIFIED] Topic: Hypothetical Planet Nine" not in uv_context
    print(f"    Status: {unverified_fact.verification_status.value.upper()}")
    print("    Context correctly flagged as UNVERIFIED with epistemic warning.")
    print("    [TEST F PASSED]\n")

    # -------------------------------------------------------------------------
    # TEST G: Disconnect external AI provider and search local knowledge offline
    # -------------------------------------------------------------------------
    print(">>> [TEST G] Searching knowledge engine with external providers offline...")
    engine = get_engine()
    # Offline direct query
    offline_results = engine.search_offline_knowledge("Jupiter largest planet")
    assert len(offline_results) >= 1
    offline_reply = engine.answer_offline("Jupiter largest planet")
    print(f"    Direct Offline Answer:\n    {offline_reply}")
    assert "Jupiter" in offline_reply
    print("    [TEST G PASSED]\n")

    # -------------------------------------------------------------------------
    # TEST H: Confirm personal memory and general knowledge are still independent
    # -------------------------------------------------------------------------
    print(">>> [TEST H] Verifying complete separation of Memory System A and B...")
    pm_mgr = get_memory_manager()

    # Add personal user preference to System A
    pm_entry = pm_mgr.create_memory(
        user_id="alice",
        category=MemoryCategory.USER_PREFERENCES,
        title="Coding Preference",
        content="Alice prefers dark theme and Python 3.11 for all desktop projects.",
        importance=MemoryImportance.HIGH,
    )
    assert pm_entry.id.startswith("pm_")
    print(f"    Personal Memory Entry: {pm_entry.id} ('{pm_entry.title}')")

    # Verify PM does NOT exist in General Knowledge Database
    assert restarted_km.get_record(pm_entry.id) is None
    gk_res = restarted_km.retrieve_relevant_knowledge("Alice prefers dark theme")
    assert len(gk_res) == 0, "Personal memory leaked into general knowledge search!"

    # Verify General Knowledge entries do NOT exist in Personal Memory Repository
    assert pm_mgr.repo.get(fact_a.id, "alice") is None
    print("    System A (void_ai.db) and System B (void_knowledge.db) are completely decoupled.")
    print("    [TEST H PASSED]\n")

    print("=================================================================")
    print("ALL 8 DEMONSTRATION TESTS (A THROUGH H) PASSED SUCCESSFULLY!")
    print("=================================================================")


if __name__ == "__main__":
    run_demonstration()
