@startuml
title Emergency Agent - Class Diagram (core)

skinparam classAttributeIconSize 0
skinparam packageStyle rectangle

package "API (FastAPI)" {
  class FastAPIApp {
    +create_app()
  }
  class Routers {
    +meta
    +environment
    +knowledge
    +reasoning
    +learning
    +search
    +planning
    +adaptation
    +patients/resources/assignments
  }
}

package "Core Agent" {
  class EmergencyAgent {
    +state: EmergencyEnvironmentState
    +knowledge_base: KnowledgeBase
    +last_deduction: DeductionResult
    +last_allocation: AllocationPlan
    +last_plan: ActionPlan
    +perceive(state)
    +add_knowledge_fact(fact)
    +derive(threshold)
    +query(goal, threshold)
    +predict_patient_risk(...)
    +assess_all_patients(...)
    +allocate_resources(...)
    +plan_actions(...)
    +run_adaptation_cycle(...)
  }
}

package "Domain" {
  class EmergencyEnvironmentState {
    +timestamp
    +patients: Dict
    +doctors: Dict
    +nurses: Dict
    +beds: Dict
    +equipment: Dict
    +assignments: List
    +waiting_queue: List
    +objectives
  }
  class Patient {
    +id
    +age
    +symptoms
    +vitals
    +vital_history
    +status
    +severity
    +predicted_risk
  }
  class VitalSigns
  class Doctor
  class Nurse
  class Bed
  class Equipment
  class Assignment
}

package "Environment" {
  class EnvironmentManager {
    +state
    +knowledge_base
    +load_state(state)
    +add_patient(patient)
    +update_patient(id, patch)
    +set_resource_availability(id, available)
    +assign(assignment)
    +subscribe(listener)
  }
}

package "Knowledge" {
  class KnowledgeBase {
    +asserted_facts
    +derived_facts
    +add_fact(fact)
    +add_derived_fact(fact)
    +rebuild_from_state(state)
    +query(predicate)
  }
  class Fact {
    +predicate
    +args
    +source
    +confidence
  }
}

package "Reasoning" {
  class ReasoningEngine {
    +unify(left,right)
    +derive(kb, threshold)
    +query(kb, goal, threshold)
  }
  class Rule
  class DeductionResult
  class QueryResult
}

package "Learning" {
  class RiskLearningService {
    +train(...)
    +evaluate()
    +predict_standalone(...)
    +predict_for_patient(...)
  }
  class RiskPrediction
  class LearningEvaluationReport
}

package "Search / Planning / Adaptation" {
  class SearchService {
    +allocate(state, facts, strategy)
    +compare(state, facts)
  }
  class PlannerService {
    +build_plan(state, facts, allocation)
  }
  class AdaptationService {
    +policy
    +status
    +observe(event)
    +classify(event)
    +should_predict()/should_replan()
  }
}

FastAPIApp --> Routers : includes
Routers --> EmergencyAgent : uses (dependency)

EmergencyAgent *-- EnvironmentManager
EmergencyAgent *-- ReasoningEngine
EmergencyAgent *-- SearchService
EmergencyAgent *-- PlannerService
EmergencyAgent *-- AdaptationService
EmergencyAgent o-- RiskLearningService : lazy init

EnvironmentManager *-- EmergencyEnvironmentState
EnvironmentManager *-- KnowledgeBase
KnowledgeBase o-- Fact
ReasoningEngine ..> KnowledgeBase
ReasoningEngine ..> Fact
ReasoningEngine --> DeductionResult
ReasoningEngine --> QueryResult

RiskLearningService --> RiskPrediction
RiskLearningService --> LearningEvaluationReport
EmergencyAgent ..> RiskPrediction : inserts ML_Risk/DL_Risk facts

EmergencyEnvironmentState o-- Patient
EmergencyEnvironmentState o-- Doctor
EmergencyEnvironmentState o-- Nurse
EmergencyEnvironmentState o-- Bed
EmergencyEnvironmentState o-- Equipment
EmergencyEnvironmentState o-- Assignment
Patient *-- VitalSigns

@enduml
