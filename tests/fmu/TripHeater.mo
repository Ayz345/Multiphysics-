within ;
model TripHeater
  "Stage 7b, M3, P5: a heat capacity, a heater switched by the library's Hysteresis on its temperature, a loss to
   ambient - only to measure state events in an OpenModelica Model Exchange FMU (library components connected)"
  parameter Modelica.Units.SI.HeatCapacity C = 1000;
  parameter Modelica.Units.SI.ThermalConductance G = 10;
  parameter Modelica.Units.SI.HeatFlowRate P = 500;
  parameter Modelica.Units.SI.Temperature T_amb = 293.15;
  parameter Modelica.Units.SI.Temperature T_low = 303.15;
  parameter Modelica.Units.SI.Temperature T_high = 313.15;
  Modelica.Thermal.HeatTransfer.Components.HeatCapacitor mass(C = C, T(start = T_amb, fixed = true));
  Modelica.Thermal.HeatTransfer.Components.ThermalConductor loss(G = G);
  Modelica.Thermal.HeatTransfer.Sources.FixedTemperature ambient(T = T_amb);
  Modelica.Thermal.HeatTransfer.Sources.PrescribedHeatFlow heater;
  Modelica.Thermal.HeatTransfer.Sensors.TemperatureSensor sensor;
  Modelica.Blocks.Logical.Hysteresis tooHot(uLow = T_low, uHigh = T_high, pre_y_start = false);
  Modelica.Blocks.Math.BooleanToReal power(realTrue = 0, realFalse = P);
  Modelica.Blocks.Interfaces.RealOutput T(unit = "K");
  Modelica.Blocks.Interfaces.RealOutput Q_heater(unit = "W");
equation
  connect(mass.port, loss.port_a);
  connect(loss.port_b, ambient.port);
  connect(heater.port, mass.port);
  connect(sensor.port, mass.port);
  connect(sensor.T, tooHot.u);
  connect(tooHot.y, power.u);
  connect(power.y, heater.Q_flow);
  T = sensor.T;
  Q_heater = power.y;
end TripHeater;
