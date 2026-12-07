@startuml
title Reasoning Activity (Forward Chaining + Query)

start
:Receive facts in KnowledgeBase;
:Load rule set;
:Set confidence threshold;

partition "Forward chaining" {
  repeat
    :Find rule whose premises unify with facts;
    if (Match found and guards pass?) then (yes)
      :Apply substitution;
      :Create conclusion fact;
      if (New fact?) then (yes)
        :Add derived fact;
        :Record trace step;
      endif
    endif
  repeat while (New facts derived?) is (yes)
}

if (Query requested?) then (yes)
  :Convert facts/rules/query to clauses;
  :Run resolution refutation;
  if (Empty clause derived?) then (yes)
    :Return entailed=true + substitutions + proof;
  else (no)
    :Return entailed=false + explanation;
  endif
else (no)
  :Return deduction trace + new facts;
endif

stop
@enduml
