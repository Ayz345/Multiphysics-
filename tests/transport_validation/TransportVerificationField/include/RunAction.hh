#ifndef RUN_ACTION_HH
#define RUN_ACTION_HH

#include "G4UserRunAction.hh"
#include "globals.hh"
#include <map>

class G4Run;

/// Accumulates energy deposited and per-particle production tallies over a
/// run, then prints a summary. Extend this to write ROOT/CSV output.
class RunAction : public G4UserRunAction
{
  public:
    RunAction() = default;
    ~RunAction() override = default;

    void BeginOfRunAction(const G4Run* run) override;
    void EndOfRunAction(const G4Run* run) override;

    void AddEdep(G4double edep) { fTotalEdep += edep; }
    void AddCounts(const std::map<G4String, G4int>& counts);
    void NotifyTargetFound(G4int eventID);

    /// Per-volume deposits. A system model needs to know where the
    /// energy landed, not just how much of it there was.
    void AddVolumeEdep(const G4String& volume, G4double edep)
    { fVolumeEdep[volume] += edep; }

  private:
    G4double fTotalEdep = 0.;
    std::map<G4String, G4double> fVolumeEdep;
    std::map<G4String, G4int> fCounts;
    G4int fTargetEvents = 0;
    G4int fFirstTargetEvent = -1;
};

#endif
