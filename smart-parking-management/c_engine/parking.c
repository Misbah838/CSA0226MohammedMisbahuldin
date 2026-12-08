#include "parking.h"
#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

int normalize_registration(const char *input, char *output, int max_len) {
    if (input == NULL || output == NULL || max_len < 2) {
        return ERR_INVALID_INPUT;
    }

    int j = 0;
    for (int i = 0; input[i] != '\0' && j < max_len - 1; i++) {
        unsigned char ch = (unsigned char)input[i];
        if (isspace(ch)) {
            continue;
        }
        if (isalnum(ch) || ch == '-') {
            output[j++] = (char)toupper(ch);
        } else {
            return ERR_INVALID_INPUT;
        }
    }
    output[j] = '\0';

    if (j < 3) {
        return ERR_INVALID_INPUT;
    }
    return ERR_OK;
}

int validate_registration(const char *reg_no) {
    char normalized[REG_NO_LEN];
    if (normalize_registration(reg_no, normalized, REG_NO_LEN) != ERR_OK) {
        return 0;
    }

    int has_alpha = 0;
    int has_digit = 0;
    size_t len = strlen(normalized);
    if (len < 3 || len >= REG_NO_LEN) {
        return 0;
    }

    for (size_t i = 0; i < len; i++) {
        unsigned char ch = (unsigned char)normalized[i];
        if (isalpha(ch)) has_alpha = 1;
        if (isdigit(ch)) has_digit = 1;
    }

    return (has_alpha || has_digit) ? 1 : 0;
}

int validate_vehicle_type(int vehicle_type) {
    return (vehicle_type == VEHICLE_CAR ||
            vehicle_type == VEHICLE_BIKE ||
            vehicle_type == VEHICLE_EV);
}

int validate_category(int category) {
    return (category == CATEGORY_STANDARD ||
            category == CATEGORY_EV_CHARGING ||
            category == CATEGORY_TWO_WHEELER ||
            category == CATEGORY_VIP);
}

const char* get_vehicle_type_name(int vehicle_type) {
    switch (vehicle_type) {
        case VEHICLE_CAR:  return "Car";
        case VEHICLE_BIKE: return "Bike";
        case VEHICLE_EV:   return "Electric Vehicle";
        default:           return "None";
    }
}

const char* get_slot_status_name(int status) {
    switch (status) {
        case SLOT_AVAILABLE:   return "Available";
        case SLOT_OCCUPIED:    return "Occupied";
        case SLOT_RESERVED:    return "Reserved";
        case SLOT_MAINTENANCE: return "Maintenance";
        default:               return "Unknown";
    }
}

const char* get_zone_label_for_slot(int slot_no, int *out_zone_type) {
    int zone_type = CATEGORY_STANDARD;
    const char *label = "Zone A";

    if (slot_no >= 1 && slot_no <= 14) {
        zone_type = CATEGORY_STANDARD;
        label = "Zone A";
    } else if (slot_no >= 15 && slot_no <= 20) {
        zone_type = CATEGORY_VIP;
        label = "VIP Zone";
    } else if (slot_no >= 21 && slot_no <= 28) {
        zone_type = CATEGORY_TWO_WHEELER;
        label = "Bike Zone";
    } else if (slot_no >= 29 && slot_no <= 36) {
        zone_type = CATEGORY_EV_CHARGING;
        label = "EV Zone";
    } else {
        zone_type = CATEGORY_STANDARD;
        label = "Zone E";
    }

    if (out_zone_type != NULL) {
        *out_zone_type = zone_type;
    }
    return label;
}

double compute_duration_hours(int64_t entry_ts, int64_t exit_ts) {
    if (exit_ts <= entry_ts) {
        return 0.25; /* Minimum simulated billable interval: 15 minutes */
    }
    double diff_seconds = (double)(exit_ts - entry_ts);
    double hours = diff_seconds / 3600.0;
    return hours < 0.01 ? 0.01 : hours;
}

int save_parking_snapshot(const ParkingSystem *sys, const char *filepath) {
    if (sys == NULL || filepath == NULL) {
        return ERR_INVALID_INPUT;
    }

    FILE *fp = fopen(filepath, "w");
    if (fp == NULL) {
        return ERR_FILE_IO;
    }

    fprintf(fp, "SMART_PARKING_SNAPSHOT_V1\n");
    fprintf(fp, "CAPACITY %d\n", sys->capacity);
    fprintf(fp, "STATS %d %d %.2f\n",
            sys->total_entries_count,
            sys->total_exits_count,
            sys->total_revenue);
    fprintf(fp, "FEES %.2f %.2f %.2f %.2f %.2f %.2f\n",
            sys->fee_config.bike_first_hour,
            sys->fee_config.bike_additional_hour,
            sys->fee_config.car_first_hour,
            sys->fee_config.car_additional_hour,
            sys->fee_config.ev_first_hour,
            sys->fee_config.ev_additional_hour);

    for (int i = 0; i < sys->capacity; i++) {
        const ParkingSlot *s = &sys->slots[i];
        fprintf(fp, "SLOT %d %d %d %d %lld %s|%s|%s\n",
                s->slot_no,
                s->status,
                s->zone_type,
                s->vehicle_type,
                (long long)s->entry_timestamp,
                s->vehicle_reg[0] ? s->vehicle_reg : "-",
                s->reserved_reg[0] ? s->reserved_reg : "-",
                s->owner_name[0] ? s->owner_name : "-");
    }

    fclose(fp);
    return ERR_OK;
}

int load_parking_snapshot(ParkingSystem *sys, const char *filepath) {
    if (sys == NULL || filepath == NULL) {
        return ERR_INVALID_INPUT;
    }

    FILE *fp = fopen(filepath, "r");
    if (fp == NULL) {
        return ERR_FILE_IO;
    }

    char header[64];
    if (fgets(header, sizeof(header), fp) == NULL) {
        fclose(fp);
        return ERR_FILE_IO;
    }

    if (strncmp(header, "SMART_PARKING_SNAPSHOT_V1", 25) != 0) {
        fclose(fp);
        return ERR_INVALID_INPUT;
    }

    int cap = DEFAULT_PARKING_SLOTS;
    if (fscanf(fp, "CAPACITY %d\n", &cap) == 1) {
        if (cap >= MIN_PARKING_SLOTS && cap <= MAX_PARKING_SLOTS) {
            sys->capacity = cap;
        }
    }

    int entries = 0, exits = 0;
    double rev = 0.0;
    if (fscanf(fp, "STATS %d %d %lf\n", &entries, &exits, &rev) == 3) {
        sys->total_entries_count = entries;
        sys->total_exits_count = exits;
        sys->total_revenue = rev;
    }

    double bf, ba, cf, ca, ef, ea;
    if (fscanf(fp, "FEES %lf %lf %lf %lf %lf %lf\n",
               &bf, &ba, &cf, &ca, &ef, &ea) == 6) {
        sys->fee_config.bike_first_hour = bf;
        sys->fee_config.bike_additional_hour = ba;
        sys->fee_config.car_first_hour = cf;
        sys->fee_config.car_additional_hour = ca;
        sys->fee_config.ev_first_hour = ef;
        sys->fee_config.ev_additional_hour = ea;
    }

    fclose(fp);
    return ERR_OK;
}
