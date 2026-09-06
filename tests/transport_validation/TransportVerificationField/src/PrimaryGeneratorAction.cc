#include "PrimaryGeneratorAction.hh"
#include "G4ParticleGun.hh"
#include "G4ParticleTable.hh"
#include "G4ParticleDefinition.hh"
#include "G4SystemOfUnits.hh"
#include "G4ThreeVector.hh"
#include "G4Event.hh"

PrimaryGeneratorAction::PrimaryGeneratorAction()
{
  fParticleGun = new G4ParticleGun(1);

  G4ParticleTable* table = G4ParticleTable::GetParticleTable();
  G4ParticleDefinition* particle = table->FindParticle("e-");
  fParticleGun->SetParticleDefinition(particle);

  fParticleGun->SetParticleEnergy(6.0*MeV);
  fParticleGun->SetParticlePosition(G4ThreeVector(
      0*cm, 0*cm,
      0*cm));
  fParticleGun->SetParticleMomentumDirection(G4ThreeVector(
      0.0, 0.0, 1.0));
}

PrimaryGeneratorAction::~PrimaryGeneratorAction()
{
  delete fParticleGun;
}

void PrimaryGeneratorAction::GeneratePrimaries(G4Event* event)
{
  fParticleGun->GeneratePrimaryVertex(event);
}
