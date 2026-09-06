#include "SteppingAction.hh"
#include "EventAction.hh"
#include "G4Step.hh"
#include "G4LogicalVolume.hh"
#include "RunAction.hh"
#include "G4RunManager.hh"

SteppingAction::SteppingAction(EventAction* eventAction)
  : fEventAction(eventAction) {}

void SteppingAction::UserSteppingAction(const G4Step* step)
{
  G4LogicalVolume* volume = step->GetPreStepPoint()->GetTouchableHandle()
                               ->GetVolume()->GetLogicalVolume();
  G4String volName = volume->GetName();

  G4double stepEdep = step->GetTotalEnergyDeposit();
  if (stepEdep > 0.) {
    auto* runAction = const_cast<RunAction*>(
        static_cast<const RunAction*>(
            G4RunManager::GetRunManager()->GetUserRunAction()));
    if (runAction) runAction->AddVolumeEdep(volName, stepEdep);
  }

  // Sensitive volumes marked in the project generator: (none marked)
  if (false) {
    G4double edep = step->GetTotalEnergyDeposit();
    if (edep > 0.) fEventAction->AddEdep(edep);
  }
}
