@startuml
title Emergency Agent - Overall Activity

start
:Start FastAPI + load EmergencyAgent;
:Environment is empty (in-memory);

if (Load sample / POST /environment/load?) then (yes)
  :EnvironmentManager validates and stores state;
  :KnowledgeBase rebuilds facts from state;
  :ReasoningEngine derives initial conclusions;
else (no)
  :Wait for API/dashboard actions;
endif

repeat
  :Receive event/request;
  if (Environment change?) then (yes)
    :Update patients/resources/assignments;
    :Rebuild KB facts;
    :Run derivation;
  elseif (Predict risk?) then (yes)
    :Run ML/DL prediction;
    :Insert ML_Risk / DL_Risk facts into KB;
    :Run derivation;
  elseif (Allocate/Plan?) then (yes)
    :Derive requirements from facts;
    :Run UCS/A* search;
    :Generate STRIPS-style plan;
  elseif (Adaptation cycle?) then (yes)
    :Classify event;
    :Derive / Predict / Replan as needed;
    :Update adaptation status;
  else (query/read)
    :Return state/facts/results;
  endif
repeat while (System running?) is (yes)

stop
@enduml
