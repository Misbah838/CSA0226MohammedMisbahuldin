#include "parking_engine.h"
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

static ParkingSystem g_parking_system;

static void safe_copy(char *dest, const char *src, size_t max_len) {
    if (dest == NULL || max_len == 0) return;
    if (src == NULL) {
        dest[0] = '\0';
        return;
    }
    strncpy(dest, src, max_len - 1);
    dest[max_len - 1] = '\0';
}

static void init_single_slot(ParkingSlot *slot, int slot_no) {
    memset(slot, 0, sizeof(ParkingSlot));
    slot->slot_no = slot_no;
    slot->status = SLOT_AVAILABLE;
    slot->vehicle_type = VEHICLE_NONE;
    slot->category = CATEGORY_STANDARD;

    int zone_type = CATEGORY_STANDARD;
    const char *label = get_zone_label_for_slot(slot_no, &zone_type);
    slot->zone_type = zone_type;
    safe_copy(slot->zone_label, label, ZONE_NAME_LEN);
}

static int is_slot_index_valid(int slot_no) {
    if (!g_parking_system.initialized) return 0;
    return (slot_no >= 1 && slot_no <= g_parking_system.capacity);
}

static int preferred_zone_for_request(int vehicle_type, int category) {
    if (category == CATEGORY_VIP) {
        return CATEGORY_VIP;
    }
    if (vehicle_type == VEHICLE_EV || category == CATEGORY_EV_CHARGING) {
        return CATEGORY_EV_CHARGING;
    }
    if (vehicle_type == VEHICLE_BIKE || category == CATEGORY_TWO_WHEELER) {
        return CATEGORY_TWO_WHEELER;
    }
    return CATEGORY_STANDARD;
}

int initialize_parking(int total_capacity) {
    if (total_capacity <= 0) {
        total_capacity = DEFAULT_PARKING_SLOTS;
    }
    if (total_capacity < MIN_PARKING_SLOTS || total_capacity > MAX_PARKING_SLOTS) {
        return ERR_INVALID_CAPACITY;
    }

    memset(&g_parking_system, 0, sizeof(ParkingSystem));
    g_parking_system.capacity = total_capacity;

    /* Default sample rates in INR */
    g_parking_system.fee_config.bike_first_hour = 20.0;
    g_parking_system.fee_config.bike_additional_hour = 10.0;
    g_parking_system.fee_config.car_first_hour = 40.0;
    g_parking_system.fee_config.car_additional_hour = 20.0;
    g_parking_system.fee_config.ev_first_hour = 30.0;
    g_parking_system.fee_config.ev_additional_hour = 15.0;

    for (int i = 0; i < MAX_PARKING_SLOTS; i++) {
        init_single_slot(&g_parking_system.slots[i], i + 1);
    }

    g_parking_system.initialized = 1;
    return ERR_OK;
}

int set_parking_capacity(int new_capacity) {
    if (!g_parking_system.initialized) {
        return initialize_parking(new_capacity);
    }
    if (new_capacity < MIN_PARKING_SLOTS || new_capacity > MAX_PARKING_SLOTS) {
        return ERR_INVALID_CAPACITY;
    }

    /* Prevent shrinking below an occupied or reserved slot */
    if (new_capacity < g_parking_system.capacity) {
        for (int i = new_capacity; i < g_parking_system.capacity; i++) {
            if (g_parking_system.slots[i].status == SLOT_OCCUPIED ||
                g_parking_system.slots[i].status == SLOT_RESERVED) {
                return ERR_SLOT_UNAVAILABLE;
            }
        }
    } else if (new_capacity > g_parking_system.capacity) {
        for (int i = g_parking_system.capacity; i < new_capacity; i++) {
            init_single_slot(&g_parking_system.slots[i], i + 1);
        }
    }

    g_parking_system.capacity = new_capacity;
    return ERR_OK;
}

int get_parking_capacity(void) {
    if (!g_parking_system.initialized) {
        initialize_parking(DEFAULT_PARKING_SLOTS);
    }
    return g_parking_system.capacity;
}

int get_available_slots(int vehicle_type) {
    if (!g_parking_system.initialized) {
        initialize_parking(DEFAULT_PARKING_SLOTS);
    }

    int count = 0;
    for (int i = 0; i < g_parking_system.capacity; i++) {
        const ParkingSlot *slot = &g_parking_system.slots[i];
        if (slot->status != SLOT_AVAILABLE) {
            continue;
        }
        if (vehicle_type == VEHICLE_NONE) {
            count++;
        } else if (vehicle_type == VEHICLE_EV) {
            if (slot->zone_type == CATEGORY_EV_CHARGING ||
                slot->zone_type == CATEGORY_STANDARD ||
                slot->zone_type == CATEGORY_VIP) {
                count++;
            }
        } else if (vehicle_type == VEHICLE_BIKE) {
            if (slot->zone_type == CATEGORY_TWO_WHEELER ||
                slot->zone_type == CATEGORY_STANDARD) {
                count++;
            }
        } else if (vehicle_type == VEHICLE_CAR) {
            if (slot->zone_type == CATEGORY_STANDARD ||
                slot->zone_type == CATEGORY_VIP ||
                slot->zone_type == CATEGORY_EV_CHARGING) {
                count++;
            }
        }
    }
    return count;
}

int check_vehicle_exists(const char *reg_no) {
    if (!g_parking_system.initialized) {
        initialize_parking(DEFAULT_PARKING_SLOTS);
    }
    char normalized[REG_NO_LEN];
    if (normalize_registration(reg_no, normalized, REG_NO_LEN) != ERR_OK) {
        return -1;
    }

    for (int i = 0; i < g_parking_system.capacity; i++) {
        const ParkingSlot *slot = &g_parking_system.slots[i];
        if (slot->status == SLOT_OCCUPIED &&
            strcmp(slot->vehicle_reg, normalized) == 0) {
            return slot->slot_no;
        }
    }
    return -1;
}

int allocate_slot(int vehicle_type, int category, const char *reg_no) {
    if (!g_parking_system.initialized) {
        initialize_parking(DEFAULT_PARKING_SLOTS);
    }
    if (!validate_vehicle_type(vehicle_type)) {
        return ERR_INVALID_INPUT;
    }
    if (!validate_category(category)) {
        category = CATEGORY_STANDARD;
    }

    char normalized[REG_NO_LEN] = "";
    if (reg_no != NULL && reg_no[0] != '\0') {
        normalize_registration(reg_no, normalized, REG_NO_LEN);
    }

    /* Pass 1: Check if this vehicle already has a reserved slot */
    if (normalized[0] != '\0') {
        for (int i = 0; i < g_parking_system.capacity; i++) {
            const ParkingSlot *slot = &g_parking_system.slots[i];
            if (slot->status == SLOT_RESERVED &&
                strcmp(slot->reserved_reg, normalized) == 0) {
                return slot->slot_no;
            }
        }
    }

    int target_zone = preferred_zone_for_request(vehicle_type, category);

    /* Pass 2: Best-fit matching preferred zone */
    for (int i = 0; i < g_parking_system.capacity; i++) {
        const ParkingSlot *slot = &g_parking_system.slots[i];
        if (slot->status == SLOT_AVAILABLE && slot->zone_type == target_zone) {
            return slot->slot_no;
        }
    }

    /* Pass 3: Fallback to Standard zone */
    for (int i = 0; i < g_parking_system.capacity; i++) {
        const ParkingSlot *slot = &g_parking_system.slots[i];
        if (slot->status == SLOT_AVAILABLE && slot->zone_type == CATEGORY_STANDARD) {
            return slot->slot_no;
        }
    }

    /* Pass 4: Fallback to any compatible available slot */
    for (int i = 0; i < g_parking_system.capacity; i++) {
        const ParkingSlot *slot = &g_parking_system.slots[i];
        if (slot->status == SLOT_AVAILABLE) {
            if (vehicle_type == VEHICLE_CAR && slot->zone_type == CATEGORY_TWO_WHEELER) {
                continue; /* Cars should not take dedicated narrow bike slots unless everything else is checked */
            }
            return slot->slot_no;
        }
    }

    /* Pass 5: Last resort for bikes into any slot, or cars if desired? Keep cars out of bike slots */
    if (vehicle_type == VEHICLE_BIKE) {
        for (int i = 0; i < g_parking_system.capacity; i++) {
            if (g_parking_system.slots[i].status == SLOT_AVAILABLE) {
                return g_parking_system.slots[i].slot_no;
            }
        }
    }

    return ERR_PARKING_FULL;
}

int release_slot(int slot_no) {
    if (!is_slot_index_valid(slot_no)) {
        return ERR_INVALID_SLOT;
    }

    ParkingSlot *slot = &g_parking_system.slots[slot_no - 1];
    slot->status = SLOT_AVAILABLE;
    slot->vehicle_type = VEHICLE_NONE;
    slot->category = CATEGORY_STANDARD;
    slot->entry_timestamp = 0;
    slot->vehicle_reg[0] = '\0';
    slot->owner_name[0] = '\0';
    slot->reserved_reg[0] = '\0';

    return ERR_OK;
}

int vehicle_entry(
    const char *reg_no,
    int vehicle_type,
    const char *owner_name,
    int category,
    int64_t entry_timestamp,
    int *out_slot_no
) {
    if (!g_parking_system.initialized) {
        initialize_parking(DEFAULT_PARKING_SLOTS);
    }

    char normalized[REG_NO_LEN];
    if (normalize_registration(reg_no, normalized, REG_NO_LEN) != ERR_OK ||
        !validate_registration(normalized)) {
        return ERR_INVALID_INPUT;
    }

    if (!validate_vehicle_type(vehicle_type)) {
        return ERR_INVALID_INPUT;
    }

    if (!validate_category(category)) {
        if (vehicle_type == VEHICLE_EV) category = CATEGORY_EV_CHARGING;
        else if (vehicle_type == VEHICLE_BIKE) category = CATEGORY_TWO_WHEELER;
        else category = CATEGORY_STANDARD;
    }

    /* Check duplicate vehicle */
    if (check_vehicle_exists(normalized) > 0) {
        return ERR_DUPLICATE_VEHICLE;
    }

    int slot_no = allocate_slot(vehicle_type, category, normalized);
    if (slot_no < 0) {
        return slot_no;
    }

    ParkingSlot *slot = &g_parking_system.slots[slot_no - 1];
    slot->status = SLOT_OCCUPIED;
    slot->vehicle_type = vehicle_type;
    slot->category = category;
    slot->entry_timestamp = (entry_timestamp > 0) ? entry_timestamp : (int64_t)time(NULL);
    safe_copy(slot->vehicle_reg, normalized, REG_NO_LEN);
    safe_copy(slot->owner_name, (owner_name != NULL && owner_name[0] != '\0') ? owner_name : "Guest Driver", OWNER_NAME_LEN);
    slot->reserved_reg[0] = '\0';

    g_parking_system.total_entries_count++;

    if (out_slot_no != NULL) {
        *out_slot_no = slot_no;
    }

    return ERR_OK;
}

double calculate_parking_fee(
    int vehicle_type,
    double duration_hours,
    double *out_base_fee,
    double *out_extra_fee
) {
    if (!g_parking_system.initialized) {
        initialize_parking(DEFAULT_PARKING_SLOTS);
    }

    double first_hour_rate = g_parking_system.fee_config.car_first_hour;
    double additional_rate = g_parking_system.fee_config.car_additional_hour;

    if (vehicle_type == VEHICLE_BIKE) {
        first_hour_rate = g_parking_system.fee_config.bike_first_hour;
        additional_rate = g_parking_system.fee_config.bike_additional_hour;
    } else if (vehicle_type == VEHICLE_EV) {
        first_hour_rate = g_parking_system.fee_config.ev_first_hour;
        additional_rate = g_parking_system.fee_config.ev_additional_hour;
    } else if (vehicle_type == VEHICLE_CAR) {
        first_hour_rate = g_parking_system.fee_config.car_first_hour;
        additional_rate = g_parking_system.fee_config.car_additional_hour;
    }

    double billable_hours = ceil(duration_hours > 0.0 ? duration_hours : 0.25);
    if (billable_hours < 1.0) {
        billable_hours = 1.0;
    }

    double base_fee = first_hour_rate;
    double extra_hours = billable_hours - 1.0;
    double extra_fee = extra_hours > 0.0 ? (extra_hours * additional_rate) : 0.0;
    double total = base_fee + extra_fee;

    if (out_base_fee != NULL) *out_base_fee = base_fee;
    if (out_extra_fee != NULL) *out_extra_fee = extra_fee;

    return total;
}

int vehicle_exit(
    const char *reg_no,
    int64_t exit_timestamp,
    int *out_slot_no,
    int *out_vehicle_type,
    int64_t *out_entry_timestamp,
    double *out_duration_hours,
    double *out_fee,
    double *out_base_fee,
    double *out_extra_fee
) {
    if (!g_parking_system.initialized) {
        initialize_parking(DEFAULT_PARKING_SLOTS);
    }

    int slot_no = check_vehicle_exists(reg_no);
    if (slot_no <= 0) {
        return ERR_VEHICLE_NOT_FOUND;
    }

    ParkingSlot *slot = &g_parking_system.slots[slot_no - 1];
    int64_t actual_exit_ts = (exit_timestamp > 0) ? exit_timestamp : (int64_t)time(NULL);
    double duration = compute_duration_hours(slot->entry_timestamp, actual_exit_ts);

    double base_fee = 0.0;
    double extra_fee = 0.0;
    double total_fee = calculate_parking_fee(slot->vehicle_type, duration, &base_fee, &extra_fee);

    if (out_slot_no != NULL) *out_slot_no = slot_no;
    if (out_vehicle_type != NULL) *out_vehicle_type = slot->vehicle_type;
    if (out_entry_timestamp != NULL) *out_entry_timestamp = slot->entry_timestamp;
    if (out_duration_hours != NULL) *out_duration_hours = duration;
    if (out_fee != NULL) *out_fee = total_fee;
    if (out_base_fee != NULL) *out_base_fee = base_fee;
    if (out_extra_fee != NULL) *out_extra_fee = extra_fee;

    g_parking_system.total_exits_count++;
    g_parking_system.total_revenue += total_fee;

    release_slot(slot_no);
    return ERR_OK;
}

int set_fee_rates(
    double bike_first,
    double bike_extra,
    double car_first,
    double car_extra,
    double ev_first,
    double ev_extra
) {
    if (!g_parking_system.initialized) {
        initialize_parking(DEFAULT_PARKING_SLOTS);
    }
    if (bike_first < 0 || bike_extra < 0 ||
        car_first < 0 || car_extra < 0 ||
        ev_first < 0 || ev_extra < 0) {
        return ERR_INVALID_INPUT;
    }

    g_parking_system.fee_config.bike_first_hour = bike_first;
    g_parking_system.fee_config.bike_additional_hour = bike_extra;
    g_parking_system.fee_config.car_first_hour = car_first;
    g_parking_system.fee_config.car_additional_hour = car_extra;
    g_parking_system.fee_config.ev_first_hour = ev_first;
    g_parking_system.fee_config.ev_additional_hour = ev_extra;
    return ERR_OK;
}

int get_fee_rates(FeeConfig *out_config) {
    if (!g_parking_system.initialized) {
        initialize_parking(DEFAULT_PARKING_SLOTS);
    }
    if (out_config == NULL) {
        return ERR_INVALID_INPUT;
    }
    *out_config = g_parking_system.fee_config;
    return ERR_OK;
}

int reserve_slot(int slot_no, const char *reg_no) {
    if (!is_slot_index_valid(slot_no)) {
        return ERR_INVALID_SLOT;
    }

    char normalized[REG_NO_LEN];
    if (normalize_registration(reg_no, normalized, REG_NO_LEN) != ERR_OK ||
        !validate_registration(normalized)) {
        return ERR_INVALID_INPUT;
    }

    /* Check if vehicle is already parked or already holds another reservation */
    if (check_vehicle_exists(normalized) > 0) {
        return ERR_DUPLICATE_VEHICLE;
    }

    ParkingSlot *slot = &g_parking_system.slots[slot_no - 1];
    if (slot->status != SLOT_AVAILABLE) {
        return ERR_SLOT_UNAVAILABLE;
    }

    slot->status = SLOT_RESERVED;
    safe_copy(slot->reserved_reg, normalized, REG_NO_LEN);
    return ERR_OK;
}

int cancel_slot_reservation(int slot_no) {
    if (!is_slot_index_valid(slot_no)) {
        return ERR_INVALID_SLOT;
    }
    ParkingSlot *slot = &g_parking_system.slots[slot_no - 1];
    if (slot->status != SLOT_RESERVED) {
        return ERR_SLOT_UNAVAILABLE;
    }
    slot->status = SLOT_AVAILABLE;
    slot->reserved_reg[0] = '\0';
    return ERR_OK;
}

int set_slot_maintenance(int slot_no, int maintenance_enabled) {
    if (!is_slot_index_valid(slot_no)) {
        return ERR_INVALID_SLOT;
    }
    ParkingSlot *slot = &g_parking_system.slots[slot_no - 1];
    if (maintenance_enabled) {
        if (slot->status == SLOT_OCCUPIED || slot->status == SLOT_RESERVED) {
            return ERR_SLOT_UNAVAILABLE;
        }
        slot->status = SLOT_MAINTENANCE;
    } else {
        if (slot->status == SLOT_MAINTENANCE) {
            slot->status = SLOT_AVAILABLE;
        }
    }
    return ERR_OK;
}

int get_parking_statistics(ParkingStats *out_stats) {
    if (!g_parking_system.initialized) {
        initialize_parking(DEFAULT_PARKING_SLOTS);
    }
    if (out_stats == NULL) {
        return ERR_INVALID_INPUT;
    }

    memset(out_stats, 0, sizeof(ParkingStats));
    out_stats->total_slots = g_parking_system.capacity;

    for (int i = 0; i < g_parking_system.capacity; i++) {
        const ParkingSlot *s = &g_parking_system.slots[i];
        if (s->status == SLOT_AVAILABLE) out_stats->available_slots++;
        else if (s->status == SLOT_OCCUPIED) {
            out_stats->occupied_slots++;
            if (s->vehicle_type == VEHICLE_CAR) out_stats->total_cars++;
            else if (s->vehicle_type == VEHICLE_BIKE) out_stats->total_bikes++;
            else if (s->vehicle_type == VEHICLE_EV) out_stats->total_evs++;
        }
        else if (s->status == SLOT_RESERVED) out_stats->reserved_slots++;
        else if (s->status == SLOT_MAINTENANCE) out_stats->maintenance_slots++;
    }

    int active_capacity = out_stats->total_slots - out_stats->maintenance_slots;
    if (active_capacity > 0) {
        out_stats->occupancy_percentage =
            ((double)out_stats->occupied_slots / (double)active_capacity) * 100.0;
    } else {
        out_stats->occupancy_percentage = 0.0;
    }

    out_stats->total_entries_count = g_parking_system.total_entries_count;
    out_stats->total_exits_count = g_parking_system.total_exits_count;
    out_stats->total_revenue = g_parking_system.total_revenue;
    return ERR_OK;
}

int get_slot_info(int slot_no, ParkingSlot *out_slot) {
    if (!is_slot_index_valid(slot_no) || out_slot == NULL) {
        return ERR_INVALID_SLOT;
    }
    *out_slot = g_parking_system.slots[slot_no - 1];
    return ERR_OK;
}

int get_all_slots(ParkingSlot *out_slots, int max_slots) {
    if (!g_parking_system.initialized) {
        initialize_parking(DEFAULT_PARKING_SLOTS);
    }
    if (out_slots == NULL || max_slots <= 0) {
        return ERR_INVALID_INPUT;
    }

    int count = (max_slots < g_parking_system.capacity) ? max_slots : g_parking_system.capacity;
    for (int i = 0; i < count; i++) {
        out_slots[i] = g_parking_system.slots[i];
    }
    return count;
}

int sync_slot_state(
    int slot_no,
    int status,
    const char *vehicle_reg,
    int vehicle_type,
    const char *owner_name,
    int category,
    int64_t entry_timestamp,
    const char *reserved_reg
) {
    if (!is_slot_index_valid(slot_no)) {
        return ERR_INVALID_SLOT;
    }
    ParkingSlot *slot = &g_parking_system.slots[slot_no - 1];
    slot->status = status;
    slot->vehicle_type = vehicle_type;
    slot->category = category > 0 ? category : CATEGORY_STANDARD;
    slot->entry_timestamp = entry_timestamp;
    safe_copy(slot->vehicle_reg, vehicle_reg, REG_NO_LEN);
    safe_copy(slot->owner_name, owner_name, OWNER_NAME_LEN);
    safe_copy(slot->reserved_reg, reserved_reg, REG_NO_LEN);
    return ERR_OK;
}

int sync_engine_totals(int total_entries, int total_exits, double total_revenue) {
    if (!g_parking_system.initialized) {
        initialize_parking(DEFAULT_PARKING_SLOTS);
    }
    g_parking_system.total_entries_count = total_entries;
    g_parking_system.total_exits_count = total_exits;
    g_parking_system.total_revenue = total_revenue;
    return ERR_OK;
}

int export_engine_snapshot(const char *filepath) {
    if (!g_parking_system.initialized) {
        return ERR_INVALID_INPUT;
    }
    return save_parking_snapshot(&g_parking_system, filepath);
}
