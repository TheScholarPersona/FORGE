"""Run the FORGE development tests. Normal server operation does not need these dependencies."""
import pathlib, subprocess, sys, shutil
root=pathlib.Path(__file__).resolve().parent
suites=['test_build_html.py','test_settings.py','test_sync_pull.py','test_sync_ops.py','test_conflict_resolution.js','test_cell_sync.py','test_delta_comparison.py','test_capacity.js','test_capacity.py','test_incremental_storage.py','test_merge.js','test_formula.js','test_factory.js','test_server.py','test_client.py','test_leadership.py','test_graph.py','test_views.py','test_formula_ui.py','test_dashboard_ui.py','test_factory_ui.py','test_nodered.py','test_events.py','test_knowledge.py','test_backup_crypto.js','test_primary.js','test_primary_ui.py','test_vault.js','test_vault_recovery.js','test_security_server.py','test_vault_ui.py','test_delta.js','test_delta_server.py','test_delta_ui.py','test_delta_vault.js','test_documents.js','test_documents_server.py','test_documents_ui.py','test_documents_sync.py','test_mind.js','test_mind_ui.py','test_mind_server.py','test_mind_semantic_ui.py','test_mind_vault.js','test_mind_embed.py','test_intelligence.js','test_intelligence_server.py','test_intelligence_ui.py','test_intelligence_flow.js','test_agents_server.py','test_agents_ui.py','test_agents_flow.js']
failed=[]
for name in suites:
    print('\n=== '+name+' ===',flush=True)
    cmd=[shutil.which('node') or 'node',name] if name.endswith('.js') else [sys.executable,name]
    try:
        if subprocess.run(cmd,cwd=root).returncode:failed.append(name)
    except OSError as exc:print(exc);failed.append(name)
print(f'\nRESULT: {len(suites)-len(failed)}/{len(suites)} suites passed; failures: {failed}')
sys.exit(bool(failed))
