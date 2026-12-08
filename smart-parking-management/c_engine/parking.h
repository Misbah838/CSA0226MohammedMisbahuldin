#ifndef PARKING_H
#define PARKING_H

#include <stdint.h>

#ifdef _WIN32
    #ifdef PARKING_EXPORTS
        #define PARKING_API __declspec(dllexport)
    #else
        #define PARKING_API __declspec(dllexport)
    #endif
#else
    #define PARKING_API __attribute__((visibility("default")))
#endif

#define MAX_PARKING_SLOTS 120
#define DEFAULT_PARKING_SLOTS 36
#define MIN_PARKING_SLOTS 30

#define REG_NO_LEN 24
#define OWNER_NAME_LEN 64
#define ZONE_NAME_LEN 16

/* Vehicle Types */
#define VEHICLE_NONE 0
#define VEHICLE_CAR  1
#define VEHICLE_BIKE 2
#define VEHICLE_EV   3

/* Parking Categories */
#define CATEGORY_STANDARD    1
#define CATEGORY_EV_CHARGING 2
#define CATEGORY_TWO_WHEELER 3
#define CATEGORY_VIP         4

/* Slot Statuses */
#define SLOT_AVAILABLE   0
#define SLOT_OCCUPIED    1
#define SLOT_RESERVED    2
#define SLOT_MAINTENANCE 3

/* Error / Status Codes */
#define ERR_OK                  0
#define ERR_INVALID_INPUT      -1
#define ERR_DUPLICATE_VEHICLE  -2
#define ERR_PARKING_FULL       -3
#define ERR_VEHICLE_NOT_FOUND  -4
#define ERR_INVALID_SLOT       -5
#define ERR_SLOT_UNAVAILABLE   -6
#define ERR_INVALID_CAPACITY   -7
#define ERR_FILE_IO            -8

typedef struct {
    int32_t slot_no;
    int32_t status;           /* SLOT_AVAILABLE, OCCUPIED, RESERVED, MAINTENANCE */
    int32_t zone_type;        /* CATEGORY_STANDARD, EV_CHARGING, TWO_WHEELER, VIP */
    char zone_label[ZONE_NAME_LEN];
    char vehicle_reg[REG_NO_LEN];
    int32_t vehicle_type;     /* VEHICLE_CAR, BIKE, EV, or NONE */
    char owner_name[OWNER_NAME_LEN];
    int32_t category;
    int64_t entry_timestamp;  /* Unix epoch seconds */
    char reserved_reg[REG_NO_LEN];
} ParkingSlot;

typedef struct {
    double bike_first_hour;
    double bike_additional_hour;
    double car_first_hour;
    double car_additional_hour;
    double ev_first_hour;
    double ev_additional_hour;
} FeeConfig;

typedef struct {
    int32_t total_slots;
    int32_t available_slots;
    int32_t occupied_slots;
    int32_t reserved_slots;
    int32_t maintenance_slots;
    int32_t total_cars;
    int32_t total_bikes;
    int32_t total_evs;
    int32_t total_entries_count;
    int32_t total_exits_count;
    double occupancy_percentage;
    double total_revenue;
} ParkingStats;

typedef struct {
    ParkingSlot slots[MAX_PARKING_SLOTS];
    int32_t capacity;
    FeeConfig fee_config;
    int32_t total_entries_count;
    int32_t total_exits_count;
    double total_revenue;
    int32_t initialized;
} ParkingSystem;

/* Core validation and utility functions (implemented in parking.c) */
PARKING_API int normalize_registration(const char *input, char *output, int max_len);
PARKING_API int validate_registration(const char *reg_no);
PARKING_API int validate_vehicle_type(int vehicle_type);
PARKING_API int validate_category(int category);
PARKING_API const char* get_vehicle_type_name(int vehicle_type);
PARKING_API const char* get_slot_status_name(int status);
PARKING_API const char* get_zone_label_for_slot(int slot_no, int *out_zone_type);
PARKING_API double compute_duration_hours(int64_t entry_ts, int64_t exit_ts);
PARKING_API int save_parking_snapshot(const ParkingSystem *sys, const char *filepath);
PARKING_API int load_parking_snapshot(ParkingSystem *sys, const char *filepath);

#endif /* PARKING_H */
