@startuml
title Learning Integration Activity (ML/DL -> KB -> Reasoning)

start
:Select patient / all patients;
:Build structured features from patient record;
:Build vital-sign sequence from history + current vitals;

fork
  :Classical ML model predicts risk;
fork again
  :DL sequence model (GRU/LSTM) predicts risk;
end fork

:Create ML_Risk and DL_Risk facts;
if (apply_to_knowledge_base?) then (yes)
  :Replace previous patient risk facts;
  :Insert new facts into KnowledgeBase;
  :Run derivation (forward chaining);
  :Collect conclusions (HighRisk/RequiresICU/...);
else (no)
  :Return predictions only;
endif

:Return assessment to API/dashboard;
stop
@enduml
