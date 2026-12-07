@startuml
title Adaptation Activity (Event -> Decision Cycle)

start
:Receive event (patient update, resource change, assignment, etc.);
:Record event in adaptation state;

:Classify event;
if (requires prediction?) then (yes)
  :Mark prediction needed;
endif
if (requires replanning?) then (yes)
  :Mark stale plan / pending replan;
endif

if (Run adaptation cycle?) then (yes)
  if (auto_derive or cycle requested?) then (yes)
    :Derive conclusions;
  endif
  if (auto_predict or requested?) then (yes)
    :Predict patient risks and update KB;
  endif
  if (auto_plan or requested?) then (yes)
    :Run search/allocation;
    :Generate new plan;
    :Clear stale/pending flags if successful;
  endif
  :Store adaptation record/status;
else (no)
  :Wait for cycle/manual trigger;
endif

:Expose status to dashboard/API;
stop
@enduml
