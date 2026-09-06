#include "DetectorConstruction.hh"
#include "G4NistManager.hh"
#include "G4Material.hh"
#include "G4Element.hh"
#include "G4Isotope.hh"
#include "G4Box.hh"
#include "G4Sphere.hh"
#include "G4Tubs.hh"
#include "G4LogicalVolume.hh"
#include "G4PVPlacement.hh"
#include "G4SystemOfUnits.hh"
#include "G4VisAttributes.hh"
#include "G4Colour.hh"

G4VPhysicalVolume* DetectorConstruction::Construct()
{
  G4NistManager* nist = G4NistManager::Instance();

  // ---- Custom material: mix_Body ----
  auto* el_mix_Body_H1 = nist->FindOrBuildElement("H");
  auto* el_mix_Body_O2 = nist->FindOrBuildElement("O");
  auto* mat_mix_Body = new G4Material("mix_Body", 1.0*g/cm3, 2, kStateLiquid, 350.0*kelvin);
  mat_mix_Body->AddElement(el_mix_Body_H1, 0.11190674437968359);
  mat_mix_Body->AddElement(el_mix_Body_O2, 0.8880932556203164);

  // ---- NIST database materials ----
  auto* mat_G4_AIR = nist->FindOrBuildMaterial("G4_AIR");

  // ---- World volume ----
  auto* solidWorld = new G4Box("World", 1.0*m, 1.0*m, 1.0*m);
  auto* logicWorld = new G4LogicalVolume(solidWorld, mat_G4_AIR, "World");
  auto* physWorld = new G4PVPlacement(nullptr, G4ThreeVector(), logicWorld, "World", nullptr, false, 0, true);

  // ---- Volume: Body ----
  auto* solidBody = new G4Box("Body", 5.0*cm, 5.0*cm, 5.0*cm);
  auto* logicBody = new G4LogicalVolume(solidBody, mat_mix_Body, "Body");
  new G4PVPlacement(nullptr, G4ThreeVector(0*cm, 0*cm, 0*cm), logicBody, "Body", logicWorld, false, 0, true);
  logicBody->SetVisAttributes(new G4VisAttributes(G4Colour(0.2, 0.5, 1, 0.5)));

  return physWorld;
}
