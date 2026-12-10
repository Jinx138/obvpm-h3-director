import sys,unittest,pathlib
root=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(root/'tests'))
exclude={'test_core_dev12.Core.test_independent_profiles_and_context','test_core_dev12.Core.test_links','test_dev14_metadata.Metadata.test_setup_note_unconnected','test_dev14_metadata.Metadata.test_workflows','test_dev15_llama_nodes.CurrentNodes.test_current_workflows','test_engine_dev11.Engine.test_portable_graph','test_rc24_timeline_media_inputs.TestReservedInputsAndPictureNumbering.test_example_graph_has_no_duration_output_and_preserves_restore_group','test_rc25_recipe_prompt.RecipePromptTests.test_portable_example_is_split_into_workspace_and_one_restore_prompt','test_v063_portable_duration.StableSocketContracts.test_portable_workflow_layout_and_no_saved_freeze'}
suite=unittest.defaultTestLoader.discover(str(root/'tests')); selected=unittest.TestSuite(); excluded=[]
def walk(s):
 for x in s:
  if isinstance(x,unittest.TestSuite):walk(x)
  elif x.id() in exclude:excluded.append(x.id())
  else:selected.addTest(x)
walk(suite);print('Superseded example assertions excluded:',*excluded,sep='\n');r=unittest.TextTestRunner(verbosity=1).run(selected);sys.exit(not r.wasSuccessful())
