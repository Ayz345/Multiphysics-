#ifndef EVENT_ACTION_HH
#define EVENT_ACTION_HH

#include "G4UserEventAction.hh"
#include "globals.hh"
#include <map>

class RunAction;

class EventAction : public G4UserEventAction
{
  public:
    explicit EventAction(RunAction* runAction);
    ~EventAction() override = default;

    void BeginOfEventAction(const G4Event*) override;
    void EndOfEventAction(const G4Event*) override;

    void AddEdep(G4double edep) { fEdep += edep; }
    void CountParticle(const G4String& name) { ++fCounts[name]; }
    void FlagTargetFound() { fTargetFound = true; }

  private:
    RunAction* fRunAction = nullptr;
    G4double fEdep = 0.;
    std::map<G4String, G4int> fCounts;
    G4bool fTargetFound = false;
};

#endif
