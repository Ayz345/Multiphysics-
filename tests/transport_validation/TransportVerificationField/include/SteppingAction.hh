#ifndef STEPPING_ACTION_HH
#define STEPPING_ACTION_HH

#include "G4UserSteppingAction.hh"
#include "globals.hh"

class EventAction;

/// Sums energy deposit for steps inside volumes marked "sensitive".
class SteppingAction : public G4UserSteppingAction
{
  public:
    explicit SteppingAction(EventAction* eventAction);
    ~SteppingAction() override = default;

    void UserSteppingAction(const G4Step* step) override;

  private:
    EventAction* fEventAction = nullptr;
};

#endif
