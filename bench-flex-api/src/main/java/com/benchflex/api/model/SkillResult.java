package com.benchflex.api.model;

import lombok.Data;
import java.util.Map;

@Data
public class SkillResult {
    private String skillName;
    private boolean success;
    private Map<String, Object> data;
    private String error;
}
