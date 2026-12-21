# Only the current milestone is built. Saved exercises in exercises/ are excluded.
# Current: M7 = M6 control (copied into exercises/m7/) + binary telemetry link. M2/M3/M4 files reused by path.
# Servo bench test: idf.py -B build_servo -DSERVO_TEST=1 build
# M11 build (RL policy): idf.py -B build_m11 -DM11_BUILD=1 build   (park: -DM11_SERVO_OFF=1)
# M9 build (predictor): idf.py -B build_m9 -DM9_BUILD=1 build
# M8 test build (does not change the default M7 build): idf.py -B build_m8 -DM8_BUILD=1 build
if(CAM_STREAM)
idf_component_register(SRCS "exercises/servo_test/cam_stream_main.c" "exercises/m4/vision.c"
                       PRIV_REQUIRES esp_driver_gpio esp_timer vfs
                       INCLUDE_DIRS "")
if(CAM_MANUAL_EXP)
target_compile_definitions(${COMPONENT_LIB} PRIVATE CAM_MANUAL_EXP=${CAM_MANUAL_EXP})
endif()
elseif(CAM_SWEEP)
idf_component_register(SRCS "exercises/servo_test/cam_sweep_main.c" "exercises/m4/vision.c" "exercises/m3/servo.c"
                              "exercises/m2/i2c_bus.c" "exercises/m2/imu.c" "exercises/m2/imu_calibration.c"
                              "exercises/m2/imu_filter.c" "exercises/m2/imu_tilt.c"
                       PRIV_REQUIRES esp_driver_gpio esp_driver_mcpwm esp_timer esp_driver_i2c esp_driver_uart vfs
                       INCLUDE_DIRS "")
target_compile_definitions(${COMPONENT_LIB} PRIVATE CAM_DUMP_ALL=1)
elseif(CAM_DUMP)
idf_component_register(SRCS "exercises/servo_test/cam_dump_main.c" "exercises/m4/vision.c" "exercises/m3/servo.c"
                       PRIV_REQUIRES esp_driver_gpio esp_driver_mcpwm esp_timer vfs
                       INCLUDE_DIRS "")
target_compile_definitions(${COMPONENT_LIB} PRIVATE CAM_DUMP_ALL=1)
if(CAM_SERVO_US)
target_compile_definitions(${COMPONENT_LIB} PRIVATE CAM_SERVO_US=${CAM_SERVO_US})
endif()
elseif(I2C_DIAG)
idf_component_register(SRCS "exercises/servo_test/i2c_diag_main.c" "exercises/m2/i2c_bus.c"
                       PRIV_REQUIRES esp_driver_gpio esp_driver_i2c vfs
                       INCLUDE_DIRS "")
elseif(SERVO_HOLD)
idf_component_register(SRCS "exercises/servo_test/servo_hold_main.c"
                              "exercises/m3/servo.c"
                              "exercises/m2/i2c_bus.c" "exercises/m2/imu.c" "exercises/m2/imu_calibration.c"
                              "exercises/m2/imu_filter.c" "exercises/m2/imu_tilt.c"
                       PRIV_REQUIRES esp_driver_gpio esp_driver_mcpwm esp_timer esp_driver_i2c esp_driver_uart vfs
                       INCLUDE_DIRS "")
elseif(IMU_SMOKE)
idf_component_register(SRCS "exercises/servo_test/imu_smoke_main.c" "exercises/m6/imu_smoke.c"
                              "exercises/m2/i2c_bus.c" "exercises/m2/imu.c" "exercises/m2/imu_calibration.c"
                              "exercises/m2/imu_filter.c" "exercises/m2/imu_tilt.c"
                       PRIV_REQUIRES esp_driver_gpio esp_timer esp_driver_i2c esp_driver_uart vfs
                       INCLUDE_DIRS "")
elseif(SERVO_TEST)
idf_component_register(SRCS "exercises/servo_test/servo_test_main.c"
                              "exercises/m3/servo.c"
                              "exercises/m2/i2c_bus.c" "exercises/m2/imu.c" "exercises/m2/imu_calibration.c"
                              "exercises/m2/imu_filter.c" "exercises/m2/imu_tilt.c"
                       PRIV_REQUIRES esp_driver_gpio esp_driver_mcpwm esp_timer esp_driver_i2c esp_driver_uart vfs
                       INCLUDE_DIRS "")
elseif(M11_BUILD)
idf_component_register(SRCS "exercises/m11/m11_main.c" "exercises/m11/control.c" "exercises/m11/commands.c" "exercises/m11/policy.c"
                              "exercises/m9/pipred.c"
                              "exercises/m8/test_seq.c" "exercises/m8/vision.c"
                              "exercises/m7/pan_imu.c" "exercises/m7/telemetry.c" "exercises/m7/link.c"
                              "exercises/m3/servo.c"
                              "exercises/m2/i2c_bus.c" "exercises/m2/imu.c" "exercises/m2/imu_calibration.c"
                              "exercises/m2/imu_filter.c" "exercises/m2/imu_tilt.c"
                       PRIV_REQUIRES esp_driver_gpio esp_driver_mcpwm esp_timer esp_driver_i2c esp_driver_uart vfs
                       INCLUDE_DIRS "")
target_compile_definitions(${COMPONENT_LIB} PRIVATE PAN_SIGN_VALUE=-1.0f)
if(M11_SERVO_OFF)
target_compile_definitions(${COMPONENT_LIB} PRIVATE M11_SERVO_OFF=1)
endif()
elseif(M9_BUILD)
idf_component_register(SRCS "exercises/m9/m9_main.c" "exercises/m9/control.c" "exercises/m9/commands.c" "exercises/m9/pipred.c"
                              "exercises/m8/test_seq.c" "exercises/m8/vision.c"
                              "exercises/m7/pan_imu.c" "exercises/m7/telemetry.c" "exercises/m7/link.c"
                              "exercises/m3/servo.c"
                              "exercises/m2/i2c_bus.c" "exercises/m2/imu.c" "exercises/m2/imu_calibration.c"
                              "exercises/m2/imu_filter.c" "exercises/m2/imu_tilt.c"
                       PRIV_REQUIRES esp_driver_gpio esp_driver_mcpwm esp_timer esp_driver_i2c esp_driver_uart vfs
                       INCLUDE_DIRS "")
target_compile_definitions(${COMPONENT_LIB} PRIVATE PAN_SIGN_VALUE=-1.0f)
if(M9_SERVO_OFF)
target_compile_definitions(${COMPONENT_LIB} PRIVATE M9_SERVO_OFF=1)
endif()
elseif(M8_BUILD)
idf_component_register(SRCS "exercises/m8/m8_main.c" "exercises/m8/control.c" "exercises/m8/commands.c"
                              "exercises/m8/test_seq.c" "exercises/m8/vision.c"
                              "exercises/m7/pan_imu.c" "exercises/m7/telemetry.c" "exercises/m7/link.c"
                              "exercises/m3/servo.c"
                              "exercises/m2/i2c_bus.c" "exercises/m2/imu.c" "exercises/m2/imu_calibration.c"
                              "exercises/m2/imu_filter.c" "exercises/m2/imu_tilt.c"
                       PRIV_REQUIRES esp_driver_gpio esp_driver_mcpwm esp_timer esp_driver_i2c esp_driver_uart vfs
                       INCLUDE_DIRS "")
target_compile_definitions(${COMPONENT_LIB} PRIVATE PAN_SIGN_VALUE=-1.0f)
else()
idf_component_register(SRCS "app_main.c" "exercises/m7/m7_main.c" "exercises/m7/control.c" "exercises/m7/pan_imu.c"
                              "exercises/m7/telemetry.c" "exercises/m7/link.c" "exercises/m7/commands.c"
                              "exercises/m3/servo.c" "exercises/m4/vision.c"
                              "exercises/m2/i2c_bus.c" "exercises/m2/imu.c" "exercises/m2/imu_calibration.c"
                              "exercises/m2/imu_filter.c" "exercises/m2/imu_tilt.c"
                       PRIV_REQUIRES esp_driver_gpio esp_driver_mcpwm esp_timer esp_driver_i2c esp_driver_uart vfs
                       INCLUDE_DIRS "")
endif()
