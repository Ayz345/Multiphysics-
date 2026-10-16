within ;
model TimeStepHeater
  "Reviewer, M3 r1: a heat capacity whose heater steps from 0 to P at t = 100 s (the library's Step block) - a time event"
  parameter Modelica.Units.SI.HeatCapacity C = 1000;
  parameter Modelica.Units.SI.ThermalConductance G = 10;
  parameter Modelica.Units.SI.HeatFlowRate P = 500;
  parameter Modelica.Units.SI.Temperature T_amb = 293.15;
  Modelica.Thermal.HeatTransfer.Components.HeatCapacitor mass(C = C, T(start = T_amb, fixed = true));
  Modelica.Thermal.HeatTransfer.Components.ThermalConductor loss(G = G);
  Modelica.Thermal.HeatTransfer.Sources.FixedTemperature ambient(T = T_amb);
  Modelica.Thermal.HeatTransfer.Sources.PrescribedHeatFlow heater;
  Modelica.Thermal.HeatTransfer.Sensors.TemperatureSensor sensor;
  Modelica.Blocks.Sources.Step power(height = P, offset = 0, startTime = 100);
  Modelica.Blocks.Interfaces.RealOutput T(unit = "K");
  Modelica.Blocks.Interfaces.RealOutput Q_heater(unit = "W");
equation
  connect(mass.port, loss.port_a);
  connect(loss.port_b, ambient.port);
  connect(heater.port, mass.port);
  connect(sensor.port, mass.port);
  connect(power.y, heater.Q_flow);
  T = sensor.T;
  Q_heater = power.y;
end TimeStepHeater;
