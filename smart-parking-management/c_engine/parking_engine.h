#ifndef PARKING_ENGINE_H
#define PARKING_ENGINE_H

#include "parking.h"

/* Engine lifecycle & initialization */
PARKING_API int initialize_parking(int total_capacity);
PARKING_API int set_parking_capacity(int new_capacity);
PARKING_API int get_parking_capacity(void);

/* Slot availability & allocation */
PARKING_API int get_available_slots(int vehicle_type);
PARKING_API int allocate_slot(int vehicle_type, int category, const char *reg_no);
PARKING_API int release_slot(int slot_no);
PARKING_API int check_vehicle_exists(const char *reg_no);

/* Vehicle entry & exit operations */
PARKING_API int vehicle_entry(
    const char *reg_no,
    int vehicle_type,
    const char *owner_name,
    int category,
    int64_t entry_timestamp,
    int *out_slot_no
);

PARKING_API int vehicle_exit(
    const char *reg_no,
    int64_t exit_timestamp,
    int *out_slot_no,
    int *out_vehicle_type,
    int64_t *out_entry_timestamp,
    double *out_duration_hours,
    double *out_fee,
    double *out_base_fee,
    double *out_extra_fee
);

/* Fee calculation & configuration */
PARKING_API double calculate_parking_fee(
    int vehicle_type,
    double duration_hours,
    double *out_base_fee,
    double *out_extra_fee
);
PARKING_API int set_fee_rates(
    double bike_first,
    double bike_extra,
    double car_first,
    double car_extra,
    double ev_first,
    double ev_extra
);
PARKING_API int get_fee_rates(FeeConfig *out_config);

/* Reservations & Maintenance */
PARKING_API int reserve_slot(int slot_no, const char *reg_no);
PARKING_API int cancel_slot_reservation(int slot_no);
PARKING_API int set_slot_maintenance(int slot_no, int maintenance_enabled);

/* Statistics & Data retrieval */
PARKING_API int get_parking_statistics(ParkingStats *out_stats);
PARKING_API int get_slot_info(int slot_no, ParkingSlot *out_slot);
PARKING_API int get_all_slots(ParkingSlot *out_slots, int max_slots);

/* State restoration & snapshot persistence (for DB sync) */
PARKING_API int sync_slot_state(
    int slot_no,
    int status,
    const char *vehicle_reg,
    int vehicle_type,
    const char *owner_name,
    int category,
    int64_t entry_timestamp,
    const char *reserved_reg
);
PARKING_API int sync_engine_totals(int total_entries, int total_exits, double total_revenue);
PARKING_API int export_engine_snapshot(const char *filepath);

#endif /* PARKING_ENGINE_H */
